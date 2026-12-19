# -*- coding: utf-8 -*-
#
# codimension - graphics python two-way code editor and analyzer
# Copyright (C) 2010-2016  Sergey Satskiy <sergey.satskiy@gmail.com>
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


"""codimension brief module info cache"""

from collections import OrderedDict
from os.path import exists, getmtime, realpath

from cdmpyparser import getBriefModuleInfoFromFile

DEFAULT_MAX_ENTRIES = 256


class BriefModuleInfoCache:
    """Provides the module info cache with an LRU entry cap."""

    def __init__(self, max_entries=DEFAULT_MAX_ENTRIES):
        # abs file path -> (modification time, mod info)
        self.__cache: OrderedDict[str, tuple] = OrderedDict()
        self.__max_entries = max(1, int(max_entries))

    def get(self, path):
        """Provides the required modinfo"""
        path = realpath(path)
        try:
            modInfo = self.__cache[path]
            if not exists(path):
                del self.__cache[path]
                raise Exception("Cannot open " + path)

            lastModTime = getmtime(path)
            if lastModTime <= modInfo[0]:
                self.__cache.move_to_end(path)
                return modInfo[1]

            # update the key
            info = getBriefModuleInfoFromFile(path)
            self.__store(path, (lastModTime, info))
            return info
        except KeyError:
            if not exists(path):
                raise Exception("Cannot open " + path)

            info = getBriefModuleInfoFromFile(path)
            self.__store(path, (getmtime(path), info))
            return info

    def __store(self, path, value) -> None:
        """Insert or refresh ``path`` and evict the least recently used entry."""
        self.__cache[path] = value
        self.__cache.move_to_end(path)
        while len(self.__cache) > self.__max_entries:
            self.__cache.popitem(last=False)

    def remove(self, path):
        """Removes one file from the map"""
        path = realpath(path)
        try:
            del self.__cache[path]
        except KeyError:
            return

    def clear(self):
        """Clears the cache"""
        self.__cache = OrderedDict()

    def __contains__(self, path):
        """True when ``path`` has a cached entry (no mtime check)."""
        return realpath(path) in self.__cache

    def size(self):
        """Number of cached paths."""
        return len(self.__cache)
