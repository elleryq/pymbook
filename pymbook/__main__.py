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
"""pymbook - Main entry point for module execution"""
import sys

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from pymbook.mainwindow import MainWindow


def main(arg=None):
    if arg is None:
        arg = sys.argv[1:]
    if len(arg) > 0:
        window = MainWindow(arg[0])
    else:
        window = MainWindow()
    Gtk.main()


if __name__ == "__main__":
    main(sys.argv[1:])
