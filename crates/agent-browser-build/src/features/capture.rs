use super::super::{
    patch::replace_once_named,
    source::{read_rewrite_source, Source},
};
use std::{
    fs,
    path::{Path, PathBuf},
};

/// Compares a conditional screenshot with the last one of the same frame.
pub(crate) fn rewrite_screenshot_baseline(contents: Source) -> Source {
    replace_once_named(
        contents,
        "frame screenshot baseline",
        "    let key = (key, signature.clone());\n",
        "    let signature = crate::scope::screenshot_signature(signature);\n    let key = (key, signature.clone());\n",
    )
}

/// Clips a page capture to the selected frame. Upstream captures the whole page
/// whichever frame is selected.
pub(crate) fn rewrite_screenshot_module(out_dir: &Path, source: &Path) -> PathBuf {
    let destination = out_dir.join("agent_browser_screenshot.rs");
    let contents = read_rewrite_source(source, "screenshot file").feature("capture");
    let contents = replace_once_named(
        contents,
        "frame screenshot clip",
        r#"    if options.full_page {
        let metrics: Value = client"#,
        r#"    let frame = crate::context::selected_frame().filter(|_| options.selector.is_none());
    if let Some(frame) = frame {
        if options.full_page {
            return Err("A frame screenshot captures the visible frame. Capture the page to use fullPage".to_string());
        }
        let rect = crate::frames::page_rect(client, session_id, iframe_sessions, &frame).await?;
        params.clip = Some(Viewport {
            x: rect.x,
            y: rect.y,
            width: rect.width,
            height: rect.height,
            scale: 1.0,
        });
    } else if options.full_page {
        let metrics: Value = client"#,
    );
    let contents = replace_once_named(
        contents,
        "frame annotation area",
        r#"                    .await?
            }
            None => None,
        }
    } else {
        None
    };
"#,
        r#"                    .await?
            }
            None => match crate::context::selected_frame() {
                Some(frame) => {
                    let rect = crate::frames::viewport_rect(client, session_id, iframe_sessions, &frame).await?;
                    Some(Rect { x: rect.x, y: rect.y, width: rect.width, height: rect.height })
                }
                None => None,
            },
        }
    } else {
        None
    };
"#,
    );
    fs::write(destination.as_path(), contents).expect("failed to write generated screenshot file");
    destination
}
