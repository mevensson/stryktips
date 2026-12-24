"""Shared CLI test harness for injecting dependencies through the public seam."""

from typing import TextIO

from flexmock import flexmock

import stryktips.core as stryktips_core
from stryktips.cli_progress import TimerFactory
from stryktips.dependencies import Dependencies


def run_main(
    dependencies: Dependencies,
    argv: list[str],
    *,
    progress_stream: TextIO | None = None,
    timer_factory: TimerFactory | None = None,
) -> int:
    """Run the CLI with dependencies injected through the public composition seam."""
    flexmock(stryktips_core, create_dependencies=lambda: dependencies)
    return stryktips_core.main(
        argv, progress_stream=progress_stream, timer_factory=timer_factory
    )
