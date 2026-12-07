"""Build, IDE and documentation paths remain excluded inside unresolved scopes."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from devrescue.data.technical_modules import map_source_path

CUTOFF = datetime(2015, 8, 6, tzinfo=UTC)


@pytest.mark.parametrize(
    "path",
    [
        "template-client/bin/com/netflix/template/client/TalkClient.class",
        "template-server/bin/com/netflix/template/server/TalkServer.class",
        "template-client/.settings/gradle/com.springsource.sts.gradle.core.prefs",
        "template-server/.settings/gradle/com.springsource.sts.gradle.refresh.prefs",
        "rxjava-core/src/perf/java/rx/jmh/README.txt",
        "README.txt",
    ],
)
def test_non_source_files_inside_ambiguous_scopes_are_excluded(path):
    rules = json.loads(Path("config/modules/rules.json").read_text(encoding="utf-8"))
    result = map_source_path(path, CUTOFF, rules)
    assert result.status == "excluded"
    assert result.reason_code == "build_or_documentation_path"
    assert result.module_id is None


@pytest.mark.parametrize(
    "path",
    [
        "template-client/src/main/java/com/netflix/template/client/TalkClient.java",
        "rxjava-core/src/perf/java/rx/ObservableCreatePerformance.java",
        "language-adaptors/rxjava-scala/src/examples/scala/rx/Example.scala",
    ],
)
def test_source_scope_decisions_are_not_inferred_from_artifact_exclusions(path):
    rules = json.loads(Path("config/modules/rules.json").read_text(encoding="utf-8"))
    result = map_source_path(path, CUTOFF, rules)
    assert result.status == "unresolved"
    assert result.reason_code == "ambiguous_source_scope"
    assert result.module_id is None
