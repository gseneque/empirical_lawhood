# SPDX-License-Identifier: MPL-2.0
"""Bind named JSON inputs to the same closed operand contract as a study's CLI."""

import argparse
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

from empirical_lawhood.api.application_contracts import MAX_REQUEST_BYTES, exact_mapping, load_application_json
from empirical_lawhood.storage.bounded_io import BoundedFileIOError, read_bounded_bytes


@dataclass(frozen=True)
class StudyRequest:
    workflow: str
    inputs: dict
    directory: Path
    validate_only: bool = False

    @classmethod
    def load(cls, path, *, validate_only=False):
        source = Path(path).absolute()
        try:
            document = load_application_json(read_bounded_bytes(source, maximum_bytes=MAX_REQUEST_BYTES))
        except BoundedFileIOError as error:
            raise ValueError("Select a regular study request within the application size limit") from error
        fields = ("schema", "version", "workflow", "inputs")
        exact_mapping(document, fields, required=fields)
        if (document["schema"] != "empirical-lawhood/study-request" or document["version"] != "1.0.0"
                or not isinstance(document["workflow"], str) or not isinstance(document["inputs"], dict)):
            raise ValueError("Expected a version 1.0.0 study request with a workflow and named inputs")
        return cls(document["workflow"], document["inputs"], source.parent, validate_only)


class ValidatedStudyRequest(Exception):
    """The complete operand contract was parsed without entering its application operation."""


class DescribeStudy:
    """Request the selected parser's named fields without entering the operation."""


class StudyDescription(Exception):
    def __init__(self, fields):
        self.fields = fields


def _type_name(kind):
    return {int: "integer", float: "decimal", Path: "path"}.get(kind, "string")


def _fields(parser):
    result = {}
    for action in parser._actions:
        if isinstance(action, argparse._HelpAction):
            continue
        if isinstance(action, argparse._SubParsersAction):
            result[action.dest] = {"required": action.required,
                                   "select": {key: _fields(sub) for key, sub in action.choices.items()}}
            continue
        is_flag = isinstance(action, (argparse._StoreTrueAction, argparse._StoreFalseAction))
        kind = "boolean" if is_flag else _type_name(action.type)
        multiple = action.nargs in ("*", "+") or isinstance(action, argparse._AppendAction)
        field = {"type": kind + ("[]" if multiple else ""), "required": action.required}
        if isinstance(action.nargs, int):
            field["items"] = [_type_name(t) for t in getattr(action, "operand_types", (action.type,) * action.nargs)]
        if action.choices is not None:
            field["choices"] = list(action.choices)
        if action.help:
            field["description"] = action.help
        result[action.dest] = field
    return result


def _operand(key, kind, value, directory):
    if kind is int:
        valid = type(value) is int
    elif kind is float:
        try:
            valid = type(value) in (int, str) and isfinite(float(value))
        except (OverflowError, ValueError):
            valid = False
    else:
        valid = isinstance(value, str)
    if not valid:
        raise ValueError(f"{key} has the wrong JSON value type")
    return str(directory / value) if kind is Path else str(value)


def _tokens(parser, inputs, directory):
    tokens = []
    group = None
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            group = action
            continue
        key = action.dest
        if isinstance(action, argparse._HelpAction) or key not in inputs:
            continue
        value = inputs.pop(key)
        option = next((name for name in action.option_strings if name.startswith("--")), None)
        if isinstance(action, (argparse._StoreTrueAction, argparse._StoreFalseAction)):
            if type(value) is not bool:
                raise ValueError(f"{key} requires a JSON boolean")
            if value == action.const:
                tokens.append(option)
            continue
        repeated = isinstance(action, argparse._AppendAction)
        vector = action.nargs in ("*", "+") or isinstance(action.nargs, int)
        if repeated or vector:
            if not isinstance(value, list):
                raise ValueError(f"{key} requires a JSON array")
        for entry in value if repeated else [value]:
            if vector:
                if not isinstance(entry, list) or (isinstance(action.nargs, int) and len(entry) != action.nargs):
                    raise ValueError(f"{key} has the wrong number of operands")
                kinds = getattr(action, "operand_types", (action.type,) * len(entry))
                items = [_operand(key, kind, item, directory) for kind, item in zip(kinds, entry, strict=True)]
            else:
                items = [_operand(key, action.type, entry, directory)]
            if option and not vector:
                tokens.append(f"{option}={items[0]}")
            else:
                if any(item.startswith("-") for item in items) and action.type not in (int, float):
                    raise ValueError(f"{key} requires an operand")
                if option:
                    tokens.append(option)
                tokens.extend(items)
    if group is not None:
        name = inputs.pop(group.dest, None)
        if not isinstance(name, str) or name not in group.choices:
            raise ValueError(f"{group.dest} must select one of {', '.join(group.choices)}")
        tokens.extend([name, *_tokens(group.choices[name], inputs, directory)])
    return tokens


def parse_study_selection(parser, selection):
    """Use one validator for named specifications and interactive command arguments."""
    if isinstance(selection, DescribeStudy):
        raise StudyDescription(_fields(parser))
    if not isinstance(selection, StudyRequest):
        return parser.parse_args(selection)
    remaining = selection.inputs.copy()
    tokens = _tokens(parser, remaining, selection.directory)
    if remaining:
        raise ValueError("Unknown study inputs: " + ", ".join(sorted(remaining)))
    result = parser.parse_args(tokens)
    if selection.validate_only:
        raise ValidatedStudyRequest
    return result


def study_source_checkout():
    """Find release assets beside an editable install or in the selected release checkout."""
    checkout = Path(__file__).resolve().parents[3]
    if (checkout / "src/empirical_lawhood/api/study_requests.py").resolve() == Path(__file__).resolve():
        return checkout
    return Path.cwd()
