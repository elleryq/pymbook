#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Markdown to Unicode Haodoo uPDB writer."""

import argparse
import os
import re
import sys

from .pdb import PDBException


PDB_HEADER_SIZE = 78
PDB_HEADER_RECORD = 76
PDB_HEADER_BOOK_TYPE = 64
PDB_CHAPTER_OFFSET = 78
UTF16_ESCAPE = b"\x1b\x00"

HEADING_RE = re.compile(r"^(#{1,2})[ \t]+(.+?)[ \t]*#*[ \t]*$")
FENCE_RE = re.compile(r"^\s*(```+|~~~+)")


def parse_markdown(markdown_text, book_title):
    """Split Markdown into (chapter title, chapter text) pairs."""
    if not isinstance(markdown_text, str):
        raise PDBException("Markdown input must be text")

    text = markdown_text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    chapters = []
    current_lines = []
    current_title = None
    in_fence = None

    for line in text.split("\n"):
        fence = FENCE_RE.match(line)
        if fence:
            marker = fence.group(1)[0]
            length = len(fence.group(1))
            if in_fence is None:
                in_fence = (marker, length)
            elif in_fence[0] == marker and length >= in_fence[1]:
                in_fence = None
            current_lines.append(line)
            continue

        heading = None if in_fence else HEADING_RE.match(line)
        if heading:
            body = "\n".join(current_lines).strip()
            if current_title is not None:
                chapters.append((current_title, body))
            elif body:
                chapters.append((book_title, body))
            title = heading.group(2).strip()
            if not title:
                raise PDBException("Markdown chapter heading is empty")
            current_title = title
            current_lines = []
        else:
            current_lines.append(line)

    if current_title is not None:
        body = "\n".join(current_lines).strip()
        chapters.append((current_title, body))
    elif current_lines:
        body = "\n".join(current_lines).strip()
        if body:
            return [(book_title, body)]
        raise PDBException("Markdown document is empty")

    if not chapters:
        raise PDBException("Markdown document is empty")
    return chapters


def _encode_utf16(text, field_name):
    if not isinstance(text, str):
        raise PDBException("%s must be text" % field_name)
    try:
        return text.encode("utf-16le")
    except UnicodeEncodeError as error:
        raise PDBException("Cannot encode %s as UTF-16: %s" % (field_name, error))


def write_updb(filename, book_title, chapters):
    """Write chapters to a Unicode Haodoo uPDB file."""
    if not filename:
        raise PDBException("Output filename is required")
    if not isinstance(book_title, str) or not book_title.strip():
        raise PDBException("Book title is required")
    if not chapters:
        raise PDBException("At least one chapter is required")

    encoded_name = _encode_utf16(book_title, "book title")
    encoded_author = _encode_utf16("", "author")
    chapter_count = str(len(chapters))
    encoded_count = _encode_utf16(chapter_count, "chapter count")

    encoded_texts = []
    for index, chapter in enumerate(chapters):
        if not isinstance(chapter, (tuple, list)) or len(chapter) != 2:
            raise PDBException("Chapter %d is invalid" % (index + 1))
        title, text = chapter
        if not isinstance(title, str) or not title.strip():
            raise PDBException("Chapter %d title is required" % (index + 1))
        if not isinstance(text, str):
            raise PDBException("Chapter %d text must be text" % (index + 1))
        encoded_texts.append(_encode_utf16(text, "chapter text") + b"\x00\x00")

    title_field = _encode_utf16(
        "\r\n".join(
            title for title, _ in chapters),
        "chapter titles")
    metadata_fields = (
        encoded_name,
        encoded_author,
        b"",
        encoded_count,
        title_field,
    )
    metadata = b"\x00" * 8 + UTF16_ESCAPE.join(metadata_fields)

    records = [metadata] + encoded_texts
    record_count = len(records)
    if record_count > 65535:
        raise PDBException("uPDB record count exceeds the 16-bit header limit")

    first_offset = PDB_CHAPTER_OFFSET + record_count * 8
    offsets = []
    next_offset = first_offset
    for record in records:
        if next_offset > 0xffffffff:
            raise PDBException("uPDB file exceeds the 32-bit offset limit")
        offsets.append(next_offset.to_bytes(4, "big") + b"\x00" * 4)
        next_offset += len(record)

    header = bytearray(PDB_HEADER_SIZE)
    header[PDB_HEADER_BOOK_TYPE:PDB_HEADER_BOOK_TYPE + 4] = b"MTIU"
    header[PDB_HEADER_RECORD:PDB_HEADER_RECORD + 2] = \
        record_count.to_bytes(2, "big")

    output = bytes(header) + b"".join(offsets) + b"".join(records)
    parent = os.path.dirname(os.path.abspath(os.fspath(filename)))
    if not os.path.isdir(parent):
        raise PDBException("Output directory does not exist")
    with open(os.fspath(filename), "wb") as file_obj:
        file_obj.write(output)
    return os.fspath(filename)


def markdown_to_updb(markdown_text, filename, book_title=None):
    """Convenience API for converting Markdown directly to uPDB."""
    if not book_title:
        book_title = os.path.splitext(os.path.basename(os.fspath(filename)))[0]
    chapters = parse_markdown(markdown_text, book_title)
    return write_updb(filename, book_title, chapters)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Create a Unicode Haodoo uPDB from Markdown.")
    parser.add_argument("markdown", help="input Markdown file")
    parser.add_argument("output", help="output uPDB file")
    parser.add_argument("--title", help="book title")
    cli_args = parser.parse_args(argv)
    try:
        with open(cli_args.markdown, "r", encoding="utf-8") as file_obj:
            markdown_text = file_obj.read()
        title = cli_args.title
        if not title:
            title = os.path.splitext(
                os.path.basename(cli_args.markdown))[0]
        markdown_to_updb(markdown_text, cli_args.output, title)
    except (OSError, PDBException, UnicodeError) as error:
        print(error, file=sys.stderr)
        return 1
    print(cli_args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
