# SPDX-License-Identifier: MPL-2.0
"""Recover the original question reason from earlier online inquiry records."""

_REOPEN_PREFIX = 'Re-establish an interrupted question in fresh context: '


def original_question_reason(text, *, retain_reopening=False):
    if not isinstance(text, str):
        return text
    start = 0
    while text.startswith(_REOPEN_PREFIX, start):
        start += len(_REOPEN_PREFIX)
    if retain_reopening and start:
        start -= len(_REOPEN_PREFIX)
    return text[start:]
