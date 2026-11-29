#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
#  Copyright (C) 2010 elleryq@gmail.com
#
#  This file is part of pymbook
#  pymbook is free software: you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  pymbook is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with pymbook.  If not, see <http://www.gnu.org/licenses/>.
"""Config"""

import os
import configparser
import io

ENTRY_SHELF_PATH = "bookshelf_path"
ENTRY_WIDTH = "width"
ENTRY_HEIGHT = "height"
ENTRY_FONT_NAME = "font_name"
ENTRY_FONT_SIZE = "font_size"
ENTRY_LINE_SPACING = "line_spacing"
ENTRY_CHARACTER_SPACING = "character_spacing"
ENTRY_CURRENT_PDB = "current_pdb"
ENTRY_CURRENT_CHAPTER = "current_chapter"
ENTRY_CURRENT_PAGE = "current_page"
ENTRY_LOG_FILENAME = "log_filename"
ENTRY_STATE = "state"

STATE_BOOKSHELF = "Shelf"
STATE_CONTENT = "Content"
STATE_READING = "Reading"

DEFAULT_FONT_NAME = "文泉驛微米黑"
DEFAULT_FONT_SIZE = 16
DEFAULT_LINE_SPACING = 12
DEFAULT_CHARACTER_SPACING = -2
DEFAULT_WIDTH = 640
DEFAULT_HEIGHT = 480
DEFAULT_SHELF_PATH = "~/download/"
DEFAULT_STATE = STATE_BOOKSHELF
DEFAULT_CONFIG_CONTENT = """
[mbook]
%s = %s
%s = %d
%s = %d
%s = %s
%s = %d
%s = %d
%s = %d
%s = %s
""" % ( ENTRY_SHELF_PATH, DEFAULT_SHELF_PATH, 
        ENTRY_WIDTH, DEFAULT_WIDTH, 
        ENTRY_HEIGHT, DEFAULT_HEIGHT,
        ENTRY_FONT_NAME, DEFAULT_FONT_NAME,
        ENTRY_FONT_SIZE, DEFAULT_FONT_SIZE,
        ENTRY_LINE_SPACING, DEFAULT_LINE_SPACING,
        ENTRY_CHARACTER_SPACING, DEFAULT_CHARACTER_SPACING,
        ENTRY_STATE, DEFAULT_STATE)

SECTION = 'mbook'

CONFIG_FILENAME = "~/.config/pymbook.conf"

class Config(object):
    def __init__(self, filename=CONFIG_FILENAME):
        self.filename = filename
        self.config = None

    def load(self):
        self.config = configparser.RawConfigParser()
        self.config.read_file(io.StringIO(DEFAULT_CONFIG_CONTENT))
        filename = os.path.expanduser(self.filename)
        if os.path.exists(filename):
            with open(filename, encoding="utf-8") as config_file:
                self.config.read_file(config_file)

    def save(self):
        filename = os.path.expanduser(self.filename)
        directory = os.path.dirname(filename)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(filename, "w", encoding="utf-8") as config_file:
            self.config.write(config_file)

    def __getitem__(self, key):
        if not self.config.has_option( SECTION, key ):
            return None
        if key in ( ENTRY_WIDTH, ENTRY_HEIGHT, ENTRY_FONT_SIZE,
                ENTRY_LINE_SPACING, ENTRY_CHARACTER_SPACING,
                ENTRY_CURRENT_CHAPTER, ENTRY_CURRENT_PAGE ):
            return self.config.getint( SECTION, key )
        else:
            return self.config.get( SECTION, key )

    def __setitem__(self, key, data):
        self.config.set(SECTION, key, str(data))
