# -*- coding: utf-8 -*-
#
# codimension - graphics python two-way code editor and analyzer
# Copyright (C) 2019  Sergey V. Satskiy sergey.satskiy@tuta.io
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.
#

"""Resource cache for the markdown renderer"""

# pylint: disable=W0702
# pylint: disable=W0703

# By default the text browser does not download the internet resource so
# this facility needs to be implemented separately

# cml 1 gb id=0 title="stdlib imports"
import datetime
import hashlib
import logging
import os.path
import time
import urllib.parse

# cml 1 ge id=0
# cml 1 gb id=1 title="project imports"
from ui.qt import QObject, QThread, pyqtSignal

from .background_task_registry import get_background_task_registry
from .fileutils import loadJSON, saveBinaryToFile, saveJSON

# cml 1 ge id=1

# Same caps as editor Download and show (H3).
TIMEOUT = 5  # timeout in seconds to do a request
MAX_BYTES = 2 * 1024 * 1024
CHUNK_BYTES = 64 * 1024
THREAD_WAIT_MS = 5000
CACHE_FILE_NAME = "cachemap.json"
_ALLOWED_SCHEMES = frozenset({"http", "https"})
_REGISTRY_NAME = "web-resource-cache"


class WebResourceError(Exception):
    """Raised when a cached web resource cannot be fetched safely."""


def is_allowed_web_resource_url(url: str) -> bool:
    """Return True when ``url`` is an absolute http or https URL."""
    parsed = urllib.parse.urlparse(url or "")
    scheme = (parsed.scheme or "").lower()
    return scheme in _ALLOWED_SCHEMES and bool(parsed.netloc)


def fetch_web_resource_bytes(
    url: str,
    *,
    timeout: float = TIMEOUT,
    max_bytes: int = MAX_BYTES,
) -> bytes:
    """Fetch ``url`` over http/https with a timeout and a hard byte cap.

    Reads the body in chunks. Raises :class:`WebResourceError` for a rejected
    scheme, a timeout, or a payload larger than ``max_bytes``.
    """
    if not is_allowed_web_resource_url(url):
        raise WebResourceError("Only http and https URLs can be downloaded")
    try:
        from utils.httpfetch import HttpFetchError, urlopen_http

        response = urlopen_http(url, timeout=timeout)
    except HttpFetchError as exc:
        raise WebResourceError(str(exc)) from exc
    except Exception as exc:
        raise WebResourceError(str(exc) or exc.__class__.__name__) from exc
    try:
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = response.read(CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise WebResourceError("Download exceeded the byte limit")
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        response.close()


class ResourceRetriever(QThread):
    """Retrieves the item from the web"""

    sigRetrieveOK = pyqtSignal(str, str, str)  # url, uuid, file
    sigRetrieveError = pyqtSignal(str, str)  # url, file

    def __init__(self, parent=None):
        QThread.__init__(self, parent)
        self.__url = None
        self.__uuid = None
        self.__fName = None

    def get(self, url, fName, uuid):
        """Initiate the resource request"""
        self.__url = url
        self.__uuid = uuid
        self.__fName = fName
        self.start()

    def run(self):
        """Run the retriever"""
        try:
            payload = fetch_web_resource_bytes(self.__url, timeout=TIMEOUT, max_bytes=MAX_BYTES)
            saveBinaryToFile(self.__fName, payload)
            self.sigRetrieveOK.emit(self.__url, self.__uuid, self.__fName)
        except Exception as exc:
            logging.error("Cannot retrieve %s: %s", self.__url, str(exc))
            self.sigRetrieveError.emit(self.__url, self.__fName)


class WebResourceCache(QObject):
    """The web resources cache"""

    sigResourceSaved = pyqtSignal(str, str, str)  # url, uuid, file

    def __init__(self, cacheDir):
        QObject.__init__(self)

        self.__urlToFileName = {}
        self.__threads = {}
        self.__cacheDir = os.path.normpath(cacheDir) + os.path.sep

        if os.path.exists(self.__cacheDir):
            if os.path.isdir(self.__cacheDir):
                if os.access(self.__cacheDir, os.W_OK):
                    self.__loadCache()
                    self.__saveCache()
                else:
                    logging.error(
                        "The web resource cache directory (%s) "
                        "does not have write permissions. There "
                        "will be no web resource downloading",
                        self.__cacheDir,
                    )
                    self.__cacheDir = None
            else:
                logging.error(
                    "The web resource cache directory path (%s) "
                    "exists and is not a directory. There will be "
                    "no web resource downloading",
                    self.__cacheDir,
                )
                self.__cacheDir = None
        else:
            # Try to create the dir
            try:
                os.mkdir(self.__cacheDir)
            except Exception as exc:
                logging.error(
                    "Error creating the web resource cache directory %s: %s There will be no web resource downloading",
                    self.__cacheDir,
                    str(exc),
                )
                self.__cacheDir = None

        get_background_task_registry().register(
            _REGISTRY_NAME,
            cancel=self.requestShutdown,
            wait=self.waitForShutdown,
            is_active=self.hasLiveThreads,
        )

    def hasLiveThreads(self) -> bool:
        """True while any retriever QThread is still running."""
        for thread in self.__threads.values():
            if thread is not None and bool(thread.isRunning()):
                return True
        return False

    def requestShutdown(self) -> None:
        """Ask retriever threads to stop; urlopen still ends at ``TIMEOUT``."""
        for thread in list(self.__threads.values()):
            try:
                thread.requestInterruption()
                thread.quit()
            except Exception:
                logging.debug("Web resource thread cancel failed", exc_info=True)

    def waitForShutdown(self, timeout_ms: int = THREAD_WAIT_MS) -> bool:
        """Join retriever threads with a shared deadline."""
        remaining_ms = max(0, int(timeout_ms))
        for thread in list(self.__threads.values()):
            if thread is None or not thread.isRunning():
                continue
            if remaining_ms <= 0:
                return False
            started = time.monotonic()
            thread.wait(remaining_ms)
            elapsed_ms = int((time.monotonic() - started) * 1000)
            remaining_ms = max(0, remaining_ms - max(elapsed_ms, 0))
        return not self.hasLiveThreads()

    def __loadCache(self):
        """Loads the cache from the disk files"""
        if self.__cacheDir is None:
            return

        # Remove too old files
        now = datetime.datetime.now()
        limit = now - datetime.timedelta(days=1)
        limit = limit.timestamp()
        for item in os.listdir(self.__cacheDir):
            if item == CACHE_FILE_NAME:
                continue
            if os.path.isfile(self.__cacheDir + item):
                modtime = os.path.getmtime(self.__cacheDir + item)
                if modtime < limit:
                    try:
                        os.unlink(self.__cacheDir + item)
                    except Exception as exc:
                        logging.error(
                            "Error removing obsolete web resource file (%s): %s", self.__cacheDir + item, str(exc)
                        )

        if os.path.exists(self.__cacheDir + CACHE_FILE_NAME):
            prevCache = loadJSON(self.__cacheDir + CACHE_FILE_NAME, "web resources cache map", None)
            for item in prevCache.items():
                if os.path.exists(item[1]):
                    self.__urlToFileName[item[0]] = item[1]

    def __saveCache(self):
        """Saves the cache to the disk"""
        if self.__cacheDir is None:
            return
        dictToSave = {}
        for item in self.__urlToFileName.items():
            if item[1] is not None:
                dictToSave[item[0]] = item[1]
        saveJSON(self.__cacheDir + CACHE_FILE_NAME, dictToSave, "web resources cache map")

    def onResourceSaved(self, url, uuid, fName):
        """Resource downloaded and saved"""
        self.__urlToFileName[url] = fName
        self.__onThreadFinish(fName)
        self.__saveCache()
        self.sigResourceSaved.emit(url, uuid, fName)

    def onResourceError(self, url, fName):
        """Error downloading the resource"""
        self.__urlToFileName[url] = None
        self.__onThreadFinish(fName)

    def __onThreadFinish(self, fName, timeout_ms=THREAD_WAIT_MS):
        """Cleans up after a retrieval thread with a bounded wait."""
        thread = self.__threads.get(fName, None)
        if thread is not None:
            self.__disconnectThread(thread)
            if not thread.wait(max(0, int(timeout_ms))):
                logging.error(
                    "Web resource thread for %s did not finish within %sms",
                    fName,
                    timeout_ms,
                )
                return
            self.__threads.pop(fName, None)

    def __connectThread(self, thread):
        """Connects the thread signals"""
        thread.sigRetrieveOK.connect(self.onResourceSaved)
        thread.sigRetrieveError.connect(self.onResourceError)

    def __disconnectThread(self, thread):
        """Connects the thread signals"""
        try:
            thread.sigRetrieveOK.disconnect(self.onResourceSaved)
            thread.sigRetrieveError.disconnect(self.onResourceError)
        except Exception:
            pass

    def getResource(self, url, uuid):
        """Provides the resource"""
        if self.__cacheDir is None:
            return None

        if not is_allowed_web_resource_url(url):
            logging.error("Rejected web resource URL scheme: %s", url)
            self.__urlToFileName[url] = None
            return None

        if url in self.__urlToFileName:
            return self.__urlToFileName[url]

        fName = self.__cacheDir + hashlib.md5(url.encode("utf-8"), usedforsecurity=False).hexdigest()
        if fName in self.__threads:
            # Reject double request
            return None

        thread = ResourceRetriever()
        self.__threads[fName] = thread
        self.__connectThread(thread)
        thread.get(url, fName, uuid)
        return None
