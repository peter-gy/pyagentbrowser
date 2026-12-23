from __future__ import annotations

from asyncio import sleep as async_sleep
from dataclasses import dataclass, replace
from pathlib import Path
from time import sleep as sync_sleep

from agentbrowser.contracts.decode import required_path
from agentbrowser.contracts.errors import ConfirmationRequired
from agentbrowser.execution.commands import AsyncExecutor, Command, Executor, result_scope
from agentbrowser.features.capture.codec import (
    screenshot_from_data,
    screenshot_observation_from_data,
)
from agentbrowser.features.capture.models import Screenshot, ScreenshotFormat, ScreenshotObservation
from agentbrowser.features.capture.params import pdf_params, screenshot_format, screenshot_params
from agentbrowser.features.capture.validation import (
    validate_screenshot_threshold,
    validate_screenshot_wait_ms,
)

DEFAULT_SCREENSHOT_WAIT_MS = 100


@dataclass(frozen=True, slots=True)
class _ScreenshotCapture:
    """Screenshot capture shared by page and frame documents."""

    executor: Executor

    def screenshot(
        self,
        path: str | Path | None = None,
        *,
        selector: str | None = None,
        full_page: bool = False,
        annotate: bool = False,
        output_dir: str | Path | None = None,
        format: ScreenshotFormat | None = None,
        quality: int | None = None,
        wait_ms: int = DEFAULT_SCREENSHOT_WAIT_MS,
    ) -> Screenshot:
        """Capture a screenshot.

        Parameters
        ----------
        path
            Optional output path.
        selector
            Optional selector to capture instead of the full viewport or page.
        full_page
            Capture the full scrollable page.
        annotate
            Include native snapshot annotations when supported.
        output_dir
            Optional output directory used by the native engine.
        format
            Image format. By default the path suffix selects it, and `png`
            applies to a path without an image suffix.
        quality
            JPEG quality from 0 through 100.
        wait_ms
            Milliseconds to wait before capture to allow recent paint to settle.

        Returns
        -------
        Screenshot
            Parsed screenshot metadata and file path.
        """
        if path is not None:
            path = Path(path).expanduser()
        if output_dir is not None:
            output_dir = Path(output_dir).expanduser()
        image_format = screenshot_format(path, format)
        params = screenshot_params(
            path=path,
            selector=selector,
            full_page=full_page,
            annotate=annotate,
            output_dir=output_dir,
            format=image_format,
            quality=quality,
        )
        _wait_before_screenshot(wait_ms)
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
        if output_dir is not None:
            output_dir.mkdir(parents=True, exist_ok=True)
        try:
            screenshot = self.executor.execute(
                Command(
                    "screenshot",
                    {**params},
                    decode=lambda data: screenshot_from_data(data, format=image_format),
                )
            )
        except ConfirmationRequired as error:
            if error.pending is not None:
                error.pending = error.pending.map(self._result)
            raise
        return self._result(screenshot)

    def screenshot_if_changed(
        self,
        path: str | Path | None = None,
        *,
        selector: str | None = None,
        full_page: bool = False,
        annotate: bool = False,
        output_dir: str | Path | None = None,
        format: ScreenshotFormat | None = None,
        quality: int | None = None,
        threshold: float = 0.0,
        wait_ms: int = DEFAULT_SCREENSHOT_WAIT_MS,
    ) -> ScreenshotObservation:
        """Write a screenshot when its changed-pixel ratio exceeds `threshold`."""
        validate_screenshot_threshold(threshold)
        validate_screenshot_wait_ms(wait_ms)
        if path is not None:
            path = Path(path).expanduser()
        if output_dir is not None:
            output_dir = Path(output_dir).expanduser()
        image_format = screenshot_format(path, format)
        params = screenshot_params(
            path=path,
            selector=selector,
            full_page=full_page,
            annotate=annotate,
            output_dir=output_dir,
            format=image_format,
            quality=quality,
            if_changed=True,
            threshold=threshold,
        )
        _wait_before_screenshot(wait_ms)
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
        if output_dir is not None:
            output_dir.mkdir(parents=True, exist_ok=True)
        try:
            observation = self.executor.execute(
                Command(
                    "screenshot",
                    {**params},
                    decode=lambda data: screenshot_observation_from_data(data, format=image_format),
                )
            )
        except ConfirmationRequired as error:
            if error.pending is not None:
                error.pending = error.pending.map(self._observation_result)
            raise
        return self._observation_result(observation)

    def _result(self, screenshot: Screenshot) -> Screenshot:
        scope = result_scope(self.executor, screenshot.raw)
        return replace(screenshot, scope=scope)

    def _observation_result(self, observation: ScreenshotObservation) -> ScreenshotObservation:
        scope = result_scope(self.executor, observation.raw)
        screenshot = observation.screenshot
        if screenshot is not None:
            screenshot = replace(screenshot, scope=scope)
        return replace(observation, screenshot=screenshot, scope=scope)


class Capture(_ScreenshotCapture):
    """Page screenshot and PDF capture helpers."""

    def pdf(
        self,
        path: str | Path | None = None,
        *,
        print_background: bool = True,
        landscape: bool = False,
        prefer_css_page_size: bool = False,
    ) -> Path:
        """Print the current page to PDF."""
        return self.executor.execute(
            Command(
                "pdf",
                {
                    **pdf_params(
                        path=path,
                        print_background=print_background,
                        landscape=landscape,
                        prefer_css_page_size=prefer_css_page_size,
                    )
                },
                decode=lambda data: required_path(data, action="pdf"),
            )
        )


@dataclass(frozen=True, slots=True)
class FrameCapture:
    """Screenshot capture for one rendered frame rectangle."""

    executor: Executor

    def screenshot(
        self,
        path: str | Path | None = None,
        *,
        selector: str | None = None,
        annotate: bool = False,
        output_dir: str | Path | None = None,
        format: ScreenshotFormat | None = None,
        quality: int | None = None,
        wait_ms: int = DEFAULT_SCREENSHOT_WAIT_MS,
    ) -> Screenshot:
        """Capture the visible frame, or the element that `selector` matches in it."""
        return _ScreenshotCapture(self.executor).screenshot(
            path,
            selector=selector,
            annotate=annotate,
            output_dir=output_dir,
            format=format,
            quality=quality,
            wait_ms=wait_ms,
        )

    def screenshot_if_changed(
        self,
        path: str | Path | None = None,
        *,
        selector: str | None = None,
        annotate: bool = False,
        output_dir: str | Path | None = None,
        format: ScreenshotFormat | None = None,
        quality: int | None = None,
        threshold: float = 0.0,
        wait_ms: int = DEFAULT_SCREENSHOT_WAIT_MS,
    ) -> ScreenshotObservation:
        """Write a capture when its changed-pixel ratio exceeds `threshold`."""
        return _ScreenshotCapture(self.executor).screenshot_if_changed(
            path,
            selector=selector,
            annotate=annotate,
            output_dir=output_dir,
            format=format,
            quality=quality,
            threshold=threshold,
            wait_ms=wait_ms,
        )


def _wait_before_screenshot(wait_ms: int) -> None:
    validate_screenshot_wait_ms(wait_ms)
    if wait_ms:
        sync_sleep(wait_ms / 1000)


@dataclass(frozen=True, slots=True)
class _AsyncScreenshotCapture:
    """Async screenshot capture shared by page and frame documents."""

    executor: AsyncExecutor

    async def screenshot(
        self,
        path: str | Path | None = None,
        *,
        selector: str | None = None,
        full_page: bool = False,
        annotate: bool = False,
        output_dir: str | Path | None = None,
        format: ScreenshotFormat | None = None,
        quality: int | None = None,
        wait_ms: int = DEFAULT_SCREENSHOT_WAIT_MS,
    ) -> Screenshot:
        """Capture a screenshot.

        Parameters
        ----------
        path
            Optional output path.
        selector
            Optional selector to capture instead of the full viewport or page.
        full_page
            Capture the full scrollable page.
        annotate
            Include native snapshot annotations when supported.
        output_dir
            Optional output directory used by the native engine.
        format
            Image format. By default the path suffix selects it, and `png`
            applies to a path without an image suffix.
        quality
            JPEG quality from 0 through 100.
        wait_ms
            Milliseconds to wait before capture to allow recent paint to settle.

        Returns
        -------
        Screenshot
            Parsed screenshot metadata and file path.
        """
        if path is not None:
            path = Path(path).expanduser()
        if output_dir is not None:
            output_dir = Path(output_dir).expanduser()
        image_format = screenshot_format(path, format)
        params = screenshot_params(
            path=path,
            selector=selector,
            full_page=full_page,
            annotate=annotate,
            output_dir=output_dir,
            format=image_format,
            quality=quality,
        )
        validate_screenshot_wait_ms(wait_ms)
        await async_sleep(wait_ms / 1000)
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
        if output_dir is not None:
            output_dir.mkdir(parents=True, exist_ok=True)
        try:
            screenshot = await self.executor.execute(
                Command(
                    "screenshot",
                    {**params},
                    decode=lambda data: screenshot_from_data(data, format=image_format),
                )
            )
        except ConfirmationRequired as error:
            if error.pending is not None:
                error.pending = error.pending.map(self._result)
            raise
        return self._result(screenshot)

    async def screenshot_if_changed(
        self,
        path: str | Path | None = None,
        *,
        selector: str | None = None,
        full_page: bool = False,
        annotate: bool = False,
        output_dir: str | Path | None = None,
        format: ScreenshotFormat | None = None,
        quality: int | None = None,
        threshold: float = 0.0,
        wait_ms: int = DEFAULT_SCREENSHOT_WAIT_MS,
    ) -> ScreenshotObservation:
        """Write a screenshot when its changed-pixel ratio exceeds `threshold`."""
        validate_screenshot_threshold(threshold)
        validate_screenshot_wait_ms(wait_ms)
        if path is not None:
            path = Path(path).expanduser()
        if output_dir is not None:
            output_dir = Path(output_dir).expanduser()
        image_format = screenshot_format(path, format)
        params = screenshot_params(
            path=path,
            selector=selector,
            full_page=full_page,
            annotate=annotate,
            output_dir=output_dir,
            format=image_format,
            quality=quality,
            if_changed=True,
            threshold=threshold,
        )
        await async_sleep(wait_ms / 1000)
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
        if output_dir is not None:
            output_dir.mkdir(parents=True, exist_ok=True)
        try:
            observation = await self.executor.execute(
                Command(
                    "screenshot",
                    {**params},
                    decode=lambda data: screenshot_observation_from_data(data, format=image_format),
                )
            )
        except ConfirmationRequired as error:
            if error.pending is not None:
                error.pending = error.pending.map(self._observation_result)
            raise
        return self._observation_result(observation)

    def _result(self, screenshot: Screenshot) -> Screenshot:
        scope = result_scope(self.executor, screenshot.raw)
        return replace(screenshot, scope=scope)

    def _observation_result(self, observation: ScreenshotObservation) -> ScreenshotObservation:
        scope = result_scope(self.executor, observation.raw)
        screenshot = observation.screenshot
        if screenshot is not None:
            screenshot = replace(screenshot, scope=scope)
        return replace(observation, screenshot=screenshot, scope=scope)


class AsyncCapture(_AsyncScreenshotCapture):
    """Async page screenshot and PDF capture helpers."""

    async def pdf(
        self,
        path: str | Path | None = None,
        *,
        print_background: bool = True,
        landscape: bool = False,
        prefer_css_page_size: bool = False,
    ) -> Path:
        """Print the current page to PDF."""
        return await self.executor.execute(
            Command(
                "pdf",
                {
                    **pdf_params(
                        path=path,
                        print_background=print_background,
                        landscape=landscape,
                        prefer_css_page_size=prefer_css_page_size,
                    )
                },
                decode=lambda data: required_path(data, action="pdf"),
            )
        )


@dataclass(frozen=True, slots=True)
class AsyncFrameCapture:
    """Async screenshot capture for one rendered frame rectangle."""

    executor: AsyncExecutor

    async def screenshot(
        self,
        path: str | Path | None = None,
        *,
        selector: str | None = None,
        annotate: bool = False,
        output_dir: str | Path | None = None,
        format: ScreenshotFormat | None = None,
        quality: int | None = None,
        wait_ms: int = DEFAULT_SCREENSHOT_WAIT_MS,
    ) -> Screenshot:
        """Capture the visible frame, or the element that `selector` matches in it."""
        return await _AsyncScreenshotCapture(self.executor).screenshot(
            path,
            selector=selector,
            annotate=annotate,
            output_dir=output_dir,
            format=format,
            quality=quality,
            wait_ms=wait_ms,
        )

    async def screenshot_if_changed(
        self,
        path: str | Path | None = None,
        *,
        selector: str | None = None,
        annotate: bool = False,
        output_dir: str | Path | None = None,
        format: ScreenshotFormat | None = None,
        quality: int | None = None,
        threshold: float = 0.0,
        wait_ms: int = DEFAULT_SCREENSHOT_WAIT_MS,
    ) -> ScreenshotObservation:
        """Write a capture when its changed-pixel ratio exceeds `threshold`."""
        return await _AsyncScreenshotCapture(self.executor).screenshot_if_changed(
            path,
            selector=selector,
            annotate=annotate,
            output_dir=output_dir,
            format=format,
            quality=quality,
            threshold=threshold,
            wait_ms=wait_ms,
        )
