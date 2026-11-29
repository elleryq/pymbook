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
"""MainWindow"""
import os
import logging
import threading

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk

from . import pdb
from . import maker
from . import config, version
from .version import APP_NAME, APP_VERSION, APP_COMMENT, APP_AUTHORS
from .pdbcontents import PDBContents
from .pdbcanvas import PDBCanvas
from .bookshelf import BookshelfWidget
from .state import (
    ShelfState, ShelfCanBackState, ContentState, ContentCanBackState,
    State, ReadingState,
)
from .translation import _
from .utils import find_pdbs, get_font_tuple, convert_pdb_to_pages


class MainWindow:
    """MainWindow"""
    def __init__(self, filename=None):
        self.requested_filename = filename
        self.chapter = -1
        self.page = -1
        self.pdb_filename = None
        self.pdb = None
        self.pref_dlg = None
        self.loading_count = 0
        self.loading_book = False
        self.shelf_loading = True
        self.config = config.Config()
        self.config.load()
        self.initialize_logging()
        self.initialize_component()

    def initialize_logging(self):
        import time
        if self.config[config.ENTRY_LOG_FILENAME]:
            logging.basicConfig(
                filename=self.config[config.ENTRY_LOG_FILENAME],
                level=logging.DEBUG)
        logging.info(">>> Start logging at %s" % time.strftime(
            "%Y-%m-%d %X", time.localtime()))

    def load_ui(self, builder):
        result = True
        try:
            builder.set_translation_domain(APP_NAME)
            glade_file = os.path.join(
                os.path.dirname(version.__file__), 'main_window.glade')
            builder.add_from_file(glade_file)
        except Exception as e:
            logging.error(e)
            err_dialog = Gtk.MessageDialog(
                parent=None,
                flags=Gtk.DialogFlags.MODAL,
                message_type=Gtk.MessageType.ERROR,
                buttons=Gtk.ButtonsType.CLOSE,
                text=repr(e))
            result = err_dialog.run()
            err_dialog.destroy()
            self.leave()
            result = False
        return result

    def initialize_recent_files(self, builder):
        self.recent = Gtk.RecentManager()
        menu_recent = Gtk.RecentChooserMenu.new_for_manager(self.recent)
        menu_recent.set_limit(10)
        self.file_filter = Gtk.RecentFilter()
        self.file_filter.add_pattern("*.pdb")
        self.file_filter.add_pattern("*.updb")
        menu_recent.set_filter(self.file_filter)
        menu_recent.connect("item-activated", self.select_recent_cb)
        menuitem_recent = builder.get_object("mi_recent_files")
        menuitem_recent.set_submenu(menu_recent)

    def create_state_from_name(self, state_name):
        states = {
            config.STATE_BOOKSHELF: ShelfState(),
            config.STATE_CONTENT: ContentState(),
            config.STATE_READING: ReadingState()
        }
        if not state_name in states:
            return None
        return states[state_name]

    def restore_state(self):
        State.config = self.config
        State.window = self

        if self.requested_filename:
            self.state = ShelfState().enter()
            self._start_book_load(
                self.requested_filename, self._requested_book_loaded)
            return

        self.state = self.create_state_from_name(
            self.config[config.ENTRY_STATE])
        if not self.state:
            self.state = ShelfState()

        if isinstance(self.state, ShelfState):
            self.state.load()
            self.state.enter()
            return

        filename = self.config[config.ENTRY_CURRENT_PDB]
        if not filename or filename == "None":
            self._fallback_to_shelf()
            return
        state = self.state
        self._start_book_load(
            filename, lambda data, error: self._restored_book_loaded(
                data, error, state))

    def _fallback_to_shelf(self):
        logging.info("Fallback to ShelfState")
        self.state = ShelfState()
        self.state.load()
        self.state.enter()

    def _initialize_data(self):
        self._run_background(
            lambda: find_pdbs(
                self.config[config.ENTRY_SHELF_PATH], strict=True),
            self._shelf_loaded)
        self.restore_state()
        return GLib.SOURCE_REMOVE

    def initialize_component(self):
        builder = Gtk.Builder()
        if not self.load_ui(builder):
            return

        self.window = builder.get_object("window1")
        self.window.set_title(APP_NAME)
        self.window.set_position(Gtk.WindowPosition.CENTER)
        # set minimal size
        self.window.set_size_request(
            config.DEFAULT_WIDTH, config.DEFAULT_HEIGHT)
        # resize to saved size
        self.window.resize(
            self.config[config.ENTRY_WIDTH], self.config[config.ENTRY_HEIGHT])

        self.btn_shelf = builder.get_object("btn_shelf")
        self.btn_content = builder.get_object("btn_content")
        self.btn_return = builder.get_object("btn_return")

        self.act_quit = builder.get_object("act_quit")
        self.act_open = builder.get_object("act_open")
        self.act_preference = builder.get_object("act_preference")
        self.act_preference.set_sensitive(False)
        self.notebook = builder.get_object("notebook1")
        self.loading_box = builder.get_object("loading_box")
        self.loading_spinner = builder.get_object("loading_spinner")

        # Recent files
        self.initialize_recent_files(builder)

        font = "%s %d" % (self.config[config.ENTRY_FONT_NAME],
                          self.config[config.ENTRY_FONT_SIZE])
        line_spacing = self.config[config.ENTRY_LINE_SPACING]
        character_spacing = self.config[config.ENTRY_CHARACTER_SPACING]

        # Add bookshelf tab
        self.bookshelf = BookshelfWidget(
            self.config[config.ENTRY_SHELF_PATH], books=[])
        self.bookshelf.set_sensitive(False)
        self.bookshelf.set_font(font)
        frame = Gtk.Frame()
        frame.show()
        frame.add(self.bookshelf)
        label = Gtk.Label(_("Bookshelf"))
        self.notebook.append_page(frame, label)
        self.bookshelf.show()

        # Add contents tab
        self.pdb_contents = PDBContents()
        self.pdb_contents.set_font(font)
        frame = Gtk.Frame()
        frame.show()
        frame.add(self.pdb_contents)
        label = Gtk.Label(_("Contents"))
        self.notebook.append_page(frame, label)
        self.pdb_contents.show()

        # Add text tab
        self.pdb_canvas = PDBCanvas()
        frame = Gtk.Frame()
        self.pdb_canvas.set_font(font)
        self.pdb_canvas.set_spacing(line_spacing, character_spacing)
        frame.add(self.pdb_canvas)
        label = Gtk.Label(_("Text"))
        self.notebook.append_page(frame, label)

        self.pdb_canvas.show()
        frame.show()

        # connect signals
        self.bookshelf.connect(
            "book_selected", self.bookshelf_book_selected_cb)
        self.pdb_contents.connect(
            "chapter_selected", self.pdb_contents_chapter_selected_cb)
        self.pdb_canvas.connect(
            "tell_callback", self.pdb_canvas_tell_callback)

        builder.connect_signals(self)
        self.window.show()
        GLib.idle_add(self._initialize_data)

    def _run_background(self, work, finished):
        self.loading_count += 1
        self.loading_box.show()
        self.loading_spinner.start()

        def run():
            try:
                result = work()
            except Exception as error:
                logging.exception("Background loading failed")
                GLib.idle_add(
                    self._finish_background, finished, None, error)
            else:
                GLib.idle_add(
                    self._finish_background, finished, result, None)

        threading.Thread(target=run, daemon=True).start()

    def _finish_background(self, finished, result, error):
        self.loading_count -= 1
        try:
            finished(result, error)
        finally:
            if self.loading_count == 0:
                self.loading_spinner.stop()
                self.loading_box.hide()
        return GLib.SOURCE_REMOVE

    def _shelf_loaded(self, books, error):
        self.shelf_loading = False
        self.act_preference.set_sensitive(not self.loading_book)
        self.bookshelf.set_sensitive(not self.loading_book)
        if error:
            logging.error("Cannot read bookshelf folder: %s", error)
            dialog = Gtk.MessageDialog(
                parent=self.window,
                flags=Gtk.DialogFlags.MODAL,
                message_type=Gtk.MessageType.ERROR,
                buttons=Gtk.ButtonsType.CLOSE,
                text=_("Cannot read the bookshelf folder."))
            dialog.format_secondary_text(str(error))
            dialog.run()
            dialog.destroy()
            return
        self.bookshelf.set_books(books)

    def _book_layout(self):
        return self.pdb_canvas.get_page_layout()

    def _load_book_data(self, filename, page_dimensions, layout):
        book = pdb.PDBFile(filename).parse()
        pages = convert_pdb_to_pages(book, *page_dimensions)
        return book, pages, layout

    def _start_book_load(self, filename, finished):
        if self.loading_book:
            return
        self.loading_book = True
        self.act_open.set_sensitive(False)
        self.bookshelf.set_sensitive(False)
        page_dimensions, layout = self._book_layout()

        def complete(data, error):
            if error is None:
                page_dimensions, layout = self._book_layout()
                if data[2] != layout:
                    self._run_background(
                        lambda: self._load_book_data(
                            filename, page_dimensions, layout),
                        complete)
                    return
            self.loading_book = False
            self.act_open.set_sensitive(True)
            self.act_preference.set_sensitive(not self.shelf_loading)
            self.bookshelf.set_sensitive(not self.shelf_loading)
            if error:
                self._show_book_error(error)
            finished(data, error)

        self._run_background(
            lambda: self._load_book_data(filename, page_dimensions, layout),
            complete)

    def _show_book_error(self, error):
        logging.error("Cannot open specified pdb: %s", repr(error))
        dialog = Gtk.MessageDialog(
            parent=self.window,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.CLOSE,
            text=_("Cannot open specified pdb."))
        dialog.format_secondary_text(str(error))
        dialog.run()
        dialog.destroy()

    def _install_pdb(self, pdb_filename, book_data):
        self.pdb, pages, layout = book_data
        self.pdb_filename = pdb_filename
        self.pdb_contents.set_pdb(self.pdb)
        self.pdb_contents.redraw_canvas()
        self.pdb_canvas.set_pdb(self.pdb, pages, layout)
        self.pdb_canvas.redraw_canvas()
        self.window.set_title("%s - %s" % (APP_NAME, self.pdb.book_name))
        uri = Gio.File.new_for_path(pdb_filename).get_uri()
        recent_data = Gtk.RecentData()
        recent_data.mime_type = "application/octet-stream"
        recent_data.app_name = APP_NAME
        recent_data.app_exec = "pymbook %u"
        recent_data.display_name = self.pdb.book_name
        self.recent.add_full(uri, recent_data)

    def _requested_book_loaded(self, data, error):
        if error:
            self.state = ShelfState().enter()
            return
        self._install_pdb(self.requested_filename, data)
        self.state = ContentState().enter()

    def _restored_book_loaded(self, data, error, state):
        if error:
            self._fallback_to_shelf()
            return
        self._install_pdb(self.config[config.ENTRY_CURRENT_PDB], data)
        try:
            state.load()
        except Exception as exception:
            logging.warning(exception)
            self._fallback_to_shelf()
            return
        self.state = state.enter()

    def open_pdb(self, pdb_filename):
        try:
            page_dimensions, layout = self._book_layout()
            data = self._load_book_data(pdb_filename, page_dimensions, layout)
        except Exception as ex:
            self._show_book_error(ex)
            return False
        self._install_pdb(pdb_filename, data)
        return True

    def leave(self):
        rect = self.window.get_allocation()
        self.config[config.ENTRY_WIDTH] = rect.width
        self.config[config.ENTRY_HEIGHT] = rect.height
        if not self.loading_book:
            self.config[config.ENTRY_CURRENT_PDB] = self.pdb_filename
        self.config.save()
        Gtk.main_quit()

    def window1_delete_event_cb(self, widget, event, data=None):
        if not self.loading_book:
            self.state.save()
        self.act_quit.activate()

    def select_recent_cb(self, menu):
        if self.loading_book:
            return
        uri = menu.get_current_item().get_uri()
        filename = Gio.File.new_for_uri(uri).get_path()
        if not filename:
            logging.error("Cannot read local path from recent URI: %s", uri)
            return

        def loaded(data, error):
            if error:
                return
            self._install_pdb(filename, data)
            self.state = ContentState().enter()

        self._start_book_load(filename, loaded)

    def act_quit_activate_cb(self, b):
        self.leave()

    def act_about_activate_cb(self, b):
        dialog=Gtk.AboutDialog()
        dialog.set_name( APP_NAME )
        dialog.set_version( APP_VERSION )
        dialog.set_authors( APP_AUTHORS )
        dialog.set_comments( APP_COMMENT )
        dialog.set_license( _("Distributed under the GPL3.") )
        dialog.run()
        dialog.destroy()

    def act_open_activate_cb(self, b):
        if self.loading_book:
            return
        dialog = Gtk.FileChooserDialog(
            title=_("Open..."),
            parent=None,
            action=Gtk.FileChooserAction.OPEN,
            buttons=(
                Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
                Gtk.STOCK_OPEN, Gtk.ResponseType.OK))
        dialog.set_default_response(Gtk.ResponseType.OK)

        _filter = Gtk.FileFilter()
        _filter.set_name(_("PDB/uPDB files"))
        _filter.add_pattern("*.pdb")
        _filter.add_pattern("*.updb")
        dialog.add_filter(_filter)

        response = dialog.run()
        if response == Gtk.ResponseType.OK:
            filename = dialog.get_filename()

            def loaded(data, error):
                if error:
                    return
                self._install_pdb(filename, data)
                self.state = ContentState().enter()
                self.state.save()

            self._start_book_load(filename, loaded)
        elif response == Gtk.ResponseType.CANCEL:
            pass
        dialog.destroy()

    def act_make_updb_activate_cb(self, b):
        input_dialog = Gtk.FileChooserDialog(
            title=_("Create uPDB from Markdown"),
            parent=self.window,
            action=Gtk.FileChooserAction.OPEN,
            buttons=(
                Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
                Gtk.STOCK_OPEN, Gtk.ResponseType.OK))
        markdown_filter = Gtk.FileFilter()
        markdown_filter.set_name(_("Markdown files"))
        markdown_filter.add_mime_type("text/markdown")
        markdown_filter.add_pattern("*.md")
        markdown_filter.add_pattern("*.markdown")
        input_dialog.add_filter(markdown_filter)

        response = input_dialog.run()
        markdown_filename = input_dialog.get_filename() \
            if response == Gtk.ResponseType.OK else None
        input_dialog.destroy()
        if not markdown_filename:
            return

        title_dialog = Gtk.Dialog(
            title=_("Create uPDB"),
            parent=self.window,
            flags=Gtk.DialogFlags.MODAL)
        title_dialog.add_button(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL)
        title_dialog.add_button(Gtk.STOCK_OK, Gtk.ResponseType.OK)
        title_dialog.set_default_response(Gtk.ResponseType.OK)
        content = title_dialog.get_content_area()
        content.set_spacing(6)
        content.set_border_width(8)
        label = Gtk.Label(label=_("Book title:"))
        label.set_xalign(0)
        title_entry = Gtk.Entry()
        title_entry.set_text(os.path.splitext(
            os.path.basename(markdown_filename))[0])
        content.pack_start(label, False, False, 0)
        content.pack_start(title_entry, False, False, 0)
        title_dialog.show_all()

        response = title_dialog.run()
        book_title = title_entry.get_text().strip() \
            if response == Gtk.ResponseType.OK else ""
        title_dialog.destroy()
        if not book_title:
            return

        output_dialog = Gtk.FileChooserDialog(
            title=_("Save uPDB"),
            parent=self.window,
            action=Gtk.FileChooserAction.SAVE,
            buttons=(
                Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
                Gtk.STOCK_SAVE, Gtk.ResponseType.OK))
        output_dialog.set_do_overwrite_confirmation(True)
        output_dialog.set_current_name(book_title + ".updb")
        output_filter = Gtk.FileFilter()
        output_filter.set_name(_("uPDB files"))
        output_filter.add_pattern("*.updb")
        output_dialog.add_filter(output_filter)

        response = output_dialog.run()
        output_filename = output_dialog.get_filename() \
            if response == Gtk.ResponseType.OK else None
        output_dialog.destroy()
        if not output_filename:
            return
        if not output_filename.lower().endswith(".updb"):
            output_filename += ".updb"

        def create_book():
            with open(markdown_filename, "r", encoding="utf-8") as file_obj:
                markdown_text = file_obj.read()
            return maker.markdown_to_updb(
                markdown_text, output_filename, book_title)

        def finished(output, error):
            if error:
                dialog = Gtk.MessageDialog(
                    parent=self.window,
                    flags=Gtk.DialogFlags.MODAL,
                    message_type=Gtk.MessageType.ERROR,
                    buttons=Gtk.ButtonsType.CLOSE,
                    text=_("Cannot create the uPDB ebook."))
                dialog.format_secondary_text(str(error))
                dialog.run()
                dialog.destroy()
                return
            dialog = Gtk.MessageDialog(
                parent=self.window,
                flags=Gtk.DialogFlags.MODAL,
                message_type=Gtk.MessageType.INFO,
                buttons=Gtk.ButtonsType.CLOSE,
                text=_("uPDB ebook created."),
                secondary_text=output)
            dialog.run()
            dialog.destroy()

        self._run_background(create_book, finished)

    def act_font_activate_cb(self, b):
        if self.loading_book:
            return
        dialog = Gtk.FontChooserDialog(_("Choose font"), None)
        dialog.set_default_response(Gtk.ResponseType.OK)
        dialog.set_font("%s %d" % (self.config[config.ENTRY_FONT_NAME],
                                   self.config[config.ENTRY_FONT_SIZE]))
        response = dialog.run()
        if response == Gtk.ResponseType.OK:
            font_name = dialog.get_font()
            self.bookshelf.set_font(font_name)
            self.pdb_contents.set_font(font_name)
            self.pdb_canvas.set_font(font_name)
            font, font_size = get_font_tuple(font_name)
            self.config[config.ENTRY_FONT_NAME] = font
            self.config[config.ENTRY_FONT_SIZE] = font_size
            self.config.save()
        dialog.destroy()
        self.pdb_contents.redraw_canvas()
        self.pdb_canvas.redraw_canvas()

    def act_index_activate_cb(self, b):
        self.state = ContentCanBackState().enter()
        self.state.save()

    def act_preference_activate_cb(self, b):
        if self.loading_book or self.shelf_loading:
            return
        try:
            builder = Gtk.Builder()
            builder.set_translation_domain(APP_NAME)
            glade_file = os.path.join(os.path.dirname(version.__file__),
                                      'preference_dialog.glade')
            pref_dlg = builder.add_from_file(glade_file)
        except Exception as e:
            logging.error(e)
            return
        pref_dlg = builder.get_object("dialog1")
        chooser_btn = builder.get_object("filechooserbutton1")
        shelf_path = os.path.expanduser(
            self.config[config.ENTRY_SHELF_PATH])
        chooser_btn.set_current_folder(shelf_path)
        line_spacing_spin = builder.get_object("line_spacing_spin")
        character_spacing_spin = builder.get_object("character_spacing_spin")
        line_spacing_spin.set_value(
            self.config[config.ENTRY_LINE_SPACING])
        character_spacing_spin.set_value(
            self.config[config.ENTRY_CHARACTER_SPACING])

        result = pref_dlg.run()
        # OK
        if result == Gtk.ResponseType.OK:
            line_spacing = int(line_spacing_spin.get_value())
            character_spacing = int(character_spacing_spin.get_value())
            self.config[config.ENTRY_LINE_SPACING] = line_spacing
            self.config[config.ENTRY_CHARACTER_SPACING] = character_spacing
            pdb_canvas = getattr(self, "pdb_canvas", None)
            if pdb_canvas is not None:
                pdb_canvas.set_spacing(line_spacing, character_spacing)
            selected_path = chooser_btn.get_filename()
            if selected_path and selected_path != shelf_path:
                try:
                    self.bookshelf.reload(selected_path)
                except OSError as error:
                    logging.error("Cannot read bookshelf folder %s: %s",
                                  selected_path, error)
                    dialog = Gtk.MessageDialog(
                        parent=pref_dlg,
                        flags=Gtk.DialogFlags.MODAL,
                        message_type=Gtk.MessageType.ERROR,
                        buttons=Gtk.ButtonsType.CLOSE,
                        text=_("Cannot read the bookshelf folder."))
                    dialog.format_secondary_text(str(error))
                    dialog.run()
                    dialog.destroy()
                else:
                    self.config[config.ENTRY_SHELF_PATH] = selected_path
        self.config.save()
        pref_dlg.destroy()

    def act_shelf_activate_cb(self, b):
        if isinstance(self.state, ReadingState):
            self.state = ShelfCanBackState().enter()
        else:
            self.state = ShelfState().enter()

    def act_return_activate_cb(self, b):
        self.state = ReadingState().enter()

    def act_export2text_activate_cb(self, b):
        dialog = Gtk.FileChooserDialog(
            title=_("Save..."),
            parent=None,
            action=Gtk.FileChooserAction.SAVE,
            buttons=(
                Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
                Gtk.STOCK_SAVE_AS, Gtk.ResponseType.OK))
        dialog.set_default_response(Gtk.ResponseType.OK)

        _filter = Gtk.FileFilter()
        _filter.set_name(_("Text files"))
        _filter.add_pattern("*.txt")
        dialog.add_filter(_filter)

        response = dialog.run()
        text_filename = (
            dialog.get_filename()
            if response == Gtk.ResponseType.OK else None
        )
        dialog.destroy()
        if not text_filename:
            return
        pages = convert_pdb_to_pages(self.pdb, 24, 35)
        with open(text_filename, "w", encoding="utf-8") as text_file:
            for chapter_num, num_in_chapter, page, _ in pages:
                for col in page:
                    text_file.write("".join(col))
                    text_file.write("\n")
        dialog = Gtk.MessageDialog(
            parent=self.window,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.CLOSE,
            text=_("Converting is finished.  The file is at '%s'") %
            text_filename)
        result = dialog.run()
        dialog.destroy()

    def pdb_contents_chapter_selected_cb(self, widget, chapter):
        if chapter == -1:
            dialog = Gtk.MessageDialog(
                parent=self.window,
                flags=Gtk.DialogFlags.MODAL,
                message_type=Gtk.MessageType.ERROR,
                buttons=Gtk.ButtonsType.CLOSE,
                text=_("No such chapter."))
            result = dialog.run()
            dialog.destroy()
            return
        logging.debug("chapter=%d" % chapter)
        self.pdb_canvas.redraw_canvas()
        self.pdb_canvas.set_chapter(chapter)
        self.state = ReadingState().enter()
        self.state.save()

    def bookshelf_book_selected_cb(self, widget, book):
        if self.loading_book:
            return
        if book == -1:
            dialog = Gtk.MessageDialog(
                parent=self.window,
                flags=Gtk.DialogFlags.MODAL,
                message_type=Gtk.MessageType.ERROR,
                buttons=Gtk.ButtonsType.CLOSE,
                text=_("No such book."))
            result = dialog.run()
            dialog.destroy()
            return

        book_name, pdb_filename = self.bookshelf.get_book(book)
        logging.debug("(%s, %s) is selected" % (book_name, pdb_filename))

        def loaded(data, error):
            if error:
                return
            self._install_pdb(pdb_filename, data)
            self.state = ContentState().enter()
            self.state.save()

        self._start_book_load(pdb_filename, loaded)

    def pdb_canvas_tell_callback(self, widget, chapter, page):
        self.chapter = chapter
        self.page = page
        self.state.save()
