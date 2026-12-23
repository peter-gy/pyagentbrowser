function() {
    const view = this.ownerDocument.defaultView;
    const r = this.getBoundingClientRect();
    const sx = this.offsetWidth ? r.width / this.offsetWidth : 1;
    const sy = this.offsetHeight ? r.height / this.offsetHeight : 1;
    let left = 0, top = 0, right = view.innerWidth, bottom = view.innerHeight;
    for (let node = this; node; node = node.parentElement || node.getRootNode().host) {
        const style = view.getComputedStyle(node);
        if ((style.rotate !== 'none' && !/^0(?:deg|rad|turn)?$/.test(style.rotate))
            || style.perspective !== 'none'
            || (style.scale !== 'none' && style.scale.split(/\s+/).some(value => Number(value) <= 0))) {
            throw new Error('Frame screenshots require positive axis-aligned transforms');
        }
        if (style.transform !== 'none') {
            const matrix = new view.DOMMatrixReadOnly(style.transform);
            if (!matrix.is2D || Math.abs(matrix.b) > 1e-8 || Math.abs(matrix.c) > 1e-8
                || matrix.a <= 0 || matrix.d <= 0) {
                throw new Error('Frame screenshots require positive axis-aligned transforms');
            }
        }
        if (node === this) continue;
        const bounds = node.getBoundingClientRect();
        const scaleX = node.offsetWidth ? bounds.width / node.offsetWidth : 1;
        const scaleY = node.offsetHeight ? bounds.height / node.offsetHeight : 1;
        if (/^(hidden|clip|scroll|auto)$/.test(style.overflowX)) {
            left = Math.max(left, bounds.x + node.clientLeft * scaleX);
            right = Math.min(right, bounds.x + (node.clientLeft + node.clientWidth) * scaleX);
        }
        if (/^(hidden|clip|scroll|auto)$/.test(style.overflowY)) {
            top = Math.max(top, bounds.y + node.clientTop * scaleY);
            bottom = Math.min(bottom, bounds.y + (node.clientTop + node.clientHeight) * scaleY);
        }
    }
    return {x: r.x + this.clientLeft * sx, y: r.y + this.clientTop * sy,
        width: this.clientWidth * sx, height: this.clientHeight * sy, sx, sy,
        left, top, right, bottom};
}
