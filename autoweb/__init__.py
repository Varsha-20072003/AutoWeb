"""Dependency-free browser automation for installed Chromium browsers."""
from .async_api import AsyncBrowser, AsyncPage, AsyncLocator
from .sync_api import Browser, Page, Locator
from .bridge import AutoWebError
from .common import read_data, write_data, window_control

__all__ = ["Browser", "Page", "Locator", "AsyncBrowser", "AsyncPage", "AsyncLocator",
           "AutoWebError", "read_data", "write_data", "window_control"]
