"""Dependency-free browser automation for installed Chromium browsers."""
from .async_api import AsyncBrowser, AsyncPage, AsyncLocator
from .sync_api import Browser, Page, Locator
from .bridge import AutoWebError
from .common import write_workbook, migrate, prepare_rows, render_report, iter_data, write_rows, recovery, read_data, write_data, window_control

__all__ = ["Browser", "Page", "Locator", "AsyncBrowser", "AsyncPage", "AsyncLocator",
           "AutoWebError", "migrate", "prepare_rows", "render_report", "iter_data", "write_rows", "write_workbook", "recovery", "read_data", "write_data", "window_control"]


def __getattr__(name):
    if name == "CopilotSession":
        from .jobs.copilot import CopilotSession
        return CopilotSession
    if name == "Job":
        from .jobs.model import Job
        return Job
    raise AttributeError(name)


__all__.extend(["Job","CopilotSession"])
