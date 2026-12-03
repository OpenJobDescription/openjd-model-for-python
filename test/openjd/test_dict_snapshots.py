# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Bindings that read a caller's ``dict`` read a snapshot of it.

Converting a value can run user code: a ``Decimal`` subclass's ``__float__``,
a ``type`` property, a type object's ``as_str``. When that code changed the
dict, PyO3's live dict iterator raised ``PanicException`` ("dictionary changed
size during iteration"). Each binding now iterates over ``dict.items()``, so
the call sees the dict as it was when the call started.
"""

from __future__ import annotations

import decimal
import tempfile
from typing import Any, Callable

import pytest

from openjd._openjd_rs import (
    FormatString,
    Session,
    StepParameterSpace,
    StepParameterSpaceIterator,
    SymbolTable,
    TaskParameterType,
    build_symbol_table,
)


def _decimal_that_adds(target: dict[str, Any], key: str, value: Any) -> decimal.Decimal:
    class Adds(decimal.Decimal):
        def __float__(self) -> float:
            target[key] = value
            return 1.5

    return Adds("1.5")


def _value_whose_type_adds(target: dict[str, Any]) -> Any:
    class Value:
        value = "1"

        @property
        def type(self) -> Any:
            target["Added"] = 1
            return TaskParameterType.INT

    return Value()


def _symbol_table_cases() -> list[Any]:
    def build(call: Callable[[dict[str, Any]], Any], key: str) -> Callable[[], Any]:
        def run() -> Any:
            values: dict[str, Any] = {}
            values[key] = _decimal_that_adds(values, "Added", 1)
            return call(values)

        return run

    return [
        pytest.param(build(build_symbol_table, "Param.X"), id="build_symbol_table"),
        pytest.param(build(SymbolTable, "X"), id="SymbolTable"),
        pytest.param(
            build(lambda d: FormatString("{{X}}").resolve(symtab=d), "X"),
            id="FormatString.resolve",
        ),
    ]


@pytest.mark.parametrize("call", _symbol_table_cases())
def test_symbol_table_conversions(call: Callable[[], Any]) -> None:
    call()


def test_step_parameter_space() -> None:
    definitions: dict[str, Any] = {}

    class Type:
        def as_str(self) -> str:
            definitions["Added"] = {"type": "INT", "range": ["1"]}
            return "INT"

    definitions["F"] = {"type": Type(), "range": ["1", "2"]}
    space = StepParameterSpace(taskParameterDefinitions=definitions)
    assert [t["F"].value for t in StepParameterSpaceIterator(space=space)] == ["1", "2"]


def test_step_parameter_space_iterator_containment() -> None:
    space = StepParameterSpace(taskParameterDefinitions={"F": {"type": "INT", "range": ["1", "2"]}})
    iterator = StepParameterSpaceIterator(space=space)
    values: dict[str, Any] = {}
    values["F"] = _value_whose_type_adds(values)
    assert values in iterator


def test_session_job_parameter_values() -> None:
    values: dict[str, Any] = {}
    values["X"] = {
        "type": "FLOAT",
        "value": _decimal_that_adds(values, "Added", {"type": "INT", "value": 1}),
    }
    Session(
        session_id="s", job_parameter_values=values, session_root_directory=tempfile.mkdtemp()
    ).cleanup()
