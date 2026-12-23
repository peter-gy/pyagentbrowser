"""Agent-first Python SDK for the native agent-browser engine."""

from importlib.metadata import PackageNotFoundError, version

from agentbrowser._native import __agent_browser_version__ as __upstream_version__
from agentbrowser._version import PACKAGE_NAME, PACKAGE_VERSION, UPSTREAM_COMMIT
from agentbrowser.browser import Browser
from agentbrowser.browser_async import AsyncBrowser
from agentbrowser.contracts.connection import ProxyConfig
from agentbrowser.contracts.errors import (
    AgentBrowserError,
    BrowserError,
    ConfirmationRequired,
    EngineUnavailableError,
    EngineWarning,
    FrameLookupError,
    NativeParseError,
    UnsupportedActionError,
)
from agentbrowser.contracts.images import ImageContent
from agentbrowser.contracts.protocol import BrowserResponse
from agentbrowser.contracts.scope import DocumentScope
from agentbrowser.execution.pending import AsyncPendingAction, PendingAction
from agentbrowser.features.capture.models import (
    Screenshot,
    ScreenshotFormat,
    ScreenshotObservation,
)
from agentbrowser.features.diagnostics.models import (
    AccessibilityAudit,
    AccessibilityCounts,
    AccessibilityIssue,
    AccessibilityNode,
    ConsoleMessage,
    PageError,
    ScreenshotDiff,
    UrlDiff,
)
from agentbrowser.features.documents.handles import Frame, Page
from agentbrowser.features.documents.handles_async import AsyncFrame, AsyncPage
from agentbrowser.features.documents.models import (
    ElementGeometry,
    HistoryResult,
    ScrollPosition,
    ScrollResult,
)
from agentbrowser.features.documents.read import ReadMode, ReadResult
from agentbrowser.features.evidence.changes import ActionResult, ActionTransitionError, SnapshotDiff
from agentbrowser.features.evidence.errors import AsyncStaleRefError, StaleRefError
from agentbrowser.features.evidence.models import SnapshotSpec
from agentbrowser.features.evidence.observation import (
    Observation,
    ObservedNetwork,
    ObservedRequest,
)
from agentbrowser.features.evidence.ref import Ref
from agentbrowser.features.evidence.ref_async import AsyncRef
from agentbrowser.features.evidence.snapshots import AsyncSnapshot, Snapshot
from agentbrowser.features.evidence.waits import Wait
from agentbrowser.features.flows.models import (
    FlowDrift,
    FlowFallback,
    FlowGap,
    FlowRecording,
    FlowRequest,
    FlowRun,
    FlowRunError,
    FlowRunStep,
    FlowStatus,
    FlowStep,
    FlowSummary,
    FlowTier,
    FlowWrite,
    FlowWriteKind,
    SavedFlow,
)
from agentbrowser.features.input.errors import FormRefusedError
from agentbrowser.features.input.models import (
    FormRefusal,
    KeyModifier,
    MouseButton,
    SelectOption,
)
from agentbrowser.features.network.models import (
    HarContentMode,
    NetworkRequest,
    RouteResponse,
)
from agentbrowser.features.queries import AsyncQuery, Query
from agentbrowser.features.session.models import (
    CloseResult,
    DashboardOptions,
    RestoreOptions,
    RestoreSaveError,
    SessionId,
    SessionStatus,
)
from agentbrowser.features.storage.models import (
    Cookie,
    StateClearResult,
    StateFile,
    StateFileDetails,
    StateLoadResult,
)
from agentbrowser.features.tabs.models import TabCloseResult, TabInfo, TabKeep, TabSwitchResult
from agentbrowser.features.webmcp.models import WebMCPInvocation, WebMCPInvocationStatus, WebMCPTool
from agentbrowser.install import BrowserInstallError, InstallResult, ensure_installed
from agentbrowser.launch import (
    BrowserEngine,
    LaunchOptions,
    SessionOptions,
)
from agentbrowser.session_id import generate_session_id as session_id

try:
    __version__ = version(PACKAGE_NAME)
except PackageNotFoundError:
    __version__ = PACKAGE_VERSION

__agent_browser_version__ = __upstream_version__
__agent_browser_commit__ = UPSTREAM_COMMIT

__all__ = [
    "AccessibilityAudit",
    "AccessibilityCounts",
    "AccessibilityIssue",
    "AccessibilityNode",
    "ActionResult",
    "ActionTransitionError",
    "AgentBrowserError",
    "AsyncBrowser",
    "AsyncFrame",
    "AsyncPage",
    "AsyncPendingAction",
    "AsyncQuery",
    "AsyncRef",
    "AsyncSnapshot",
    "AsyncStaleRefError",
    "Browser",
    "BrowserEngine",
    "BrowserError",
    "BrowserInstallError",
    "BrowserResponse",
    "CloseResult",
    "ConfirmationRequired",
    "ConsoleMessage",
    "Cookie",
    "DashboardOptions",
    "DocumentScope",
    "ElementGeometry",
    "EngineUnavailableError",
    "EngineWarning",
    "FlowDrift",
    "FlowFallback",
    "FlowGap",
    "FlowRecording",
    "FlowRequest",
    "FlowRun",
    "FlowRunError",
    "FlowRunStep",
    "FlowStatus",
    "FlowStep",
    "FlowSummary",
    "FlowTier",
    "FlowWrite",
    "FlowWriteKind",
    "FormRefusal",
    "FormRefusedError",
    "Frame",
    "FrameLookupError",
    "HarContentMode",
    "HistoryResult",
    "ImageContent",
    "InstallResult",
    "KeyModifier",
    "LaunchOptions",
    "MouseButton",
    "NativeParseError",
    "NetworkRequest",
    "Observation",
    "ObservedNetwork",
    "ObservedRequest",
    "Page",
    "PageError",
    "PendingAction",
    "ProxyConfig",
    "Query",
    "ReadMode",
    "ReadResult",
    "Ref",
    "RestoreOptions",
    "RestoreSaveError",
    "RouteResponse",
    "SavedFlow",
    "Screenshot",
    "ScreenshotDiff",
    "ScreenshotFormat",
    "ScreenshotObservation",
    "ScrollPosition",
    "ScrollResult",
    "SelectOption",
    "SessionId",
    "SessionOptions",
    "SessionStatus",
    "Snapshot",
    "SnapshotDiff",
    "SnapshotSpec",
    "StaleRefError",
    "StateClearResult",
    "StateFile",
    "StateFileDetails",
    "StateLoadResult",
    "TabCloseResult",
    "TabInfo",
    "TabKeep",
    "TabSwitchResult",
    "UnsupportedActionError",
    "UrlDiff",
    "Wait",
    "WebMCPInvocation",
    "WebMCPInvocationStatus",
    "WebMCPTool",
    "ensure_installed",
    "session_id",
]
