import os
import pytest
import shutil
from supermutes import dot

import mark2confluence.main as main

RESOURCE_DIR = f"{os.path.dirname(os.path.abspath(__file__))}/resources"
WORKSPACE = os.path.realpath(f"{os.path.dirname(os.path.abspath(__file__))}/..")

def clean_github_environment_variables():
    if(os.getenv("CI", False)):
        for env_var in os.environ.keys():
            if env_var.startswith("GITHUB"):
                os.environ.pop(env_var)

def test_load_vars_without_env():
    clean_github_environment_variables()
    main.load_vars()
    assert main.cfg.inputs == main.DEFAULT_INPUTS
    assert main.cfg.github == main.DEFAULT_GITHUB

def test_load_env_prefixes():
    prefixes = main.ENV_PREFIXES
    os.environ[f"{prefixes['inputs']}DOC_DIR_PATTERN"] = "foo"
    os.environ[f"{prefixes['github']}REPOSITORY"] = "foo"
    main.load_vars()
    assert main.cfg.inputs["DOC_DIR_PATTERN"] == "foo"
    assert main.cfg.github["REPOSITORY"] == "foo"
    # ACTIONS_* / RUNNER_* (runtime tokens) are not loaded
    assert set(main.cfg.keys()) == {"inputs", "github"}

def test_load_vars_debug_log_redacts_secrets(monkeypatch):
    messages = []
    main.logger.remove()
    handler = main.logger.add(lambda m: messages.append(str(m)), level="DEBUG")
    monkeypatch.setenv("INPUT_CONFLUENCE_PASSWORD", "s3cr3t-password")
    monkeypatch.setenv("GITHUB_TOKEN", "ghs_s3cr3t")
    monkeypatch.setenv("ACTIONS_RUNTIME_TOKEN", "runtime-s3cr3t")
    try:
        main.load_vars()
    finally:
        main.logger.remove(handler)
    logged = "".join(messages)
    assert "CONFLUENCE_PASSWORD" in logged
    assert "s3cr3t" not in logged
    # the real values are still loaded
    assert main.cfg.inputs.CONFLUENCE_PASSWORD == "s3cr3t-password"

def test_redact():
    config = {"inputs": {"CONFLUENCE_PASSWORD": "x", "MY_API_KEY": "y", "EMPTY_TOKEN": "", "DOC_DIR": "docs"}}
    assert main.redact(config) == {"inputs": {"CONFLUENCE_PASSWORD": main.REDACTED, "MY_API_KEY": main.REDACTED, "EMPTY_TOKEN": "", "DOC_DIR": "docs"}}

@pytest.mark.parametrize("level, debug_logged", [(None, False), ("info", False), ("DEBUG", True), ("not-a-level", False)])
def test_setup_logging_level(monkeypatch, capsys, level, debug_logged):
    if level is None:
        monkeypatch.delenv("LOGURU_LEVEL", raising=False)
    else:
        monkeypatch.setenv("LOGURU_LEVEL", level)
    main.setup_logging()
    main.logger.debug("debug-marker")
    assert ("debug-marker" in capsys.readouterr().err) == debug_logged

def test_begins_with_mark_headers():
    resource_directory = f"{RESOURCE_DIR}/markdown/test_begins_with_mark_headers"
    assert main.begins_with_mark_headers(f"{resource_directory}/with_mark_space_header.md")
    assert main.begins_with_mark_headers(f"{resource_directory}/with_mark_parent_header.md")
    assert main.begins_with_mark_headers(f"{resource_directory}/with_mark_title_header.md")
    assert not main.begins_with_mark_headers(f"{resource_directory}/without_mark_headers.md")
    assert not main.begins_with_mark_headers(f"{resource_directory}/with_mark_headers_in_the_content.md")

def test_check_header_template():
    assert main.check_header_template("Valid Jinja2 {{ var }}")
    with pytest.raises(SystemExit, match="1"):
        main.check_header_template("{{")


def test_default_header_template():
    assert main.check_header_template(main.DEFAULT_INPUTS["HEADER_TEMPLATE"])

@pytest.mark.parametrize(
    "file,expected_index,raises",
    [
        ("with_standard_mark_headers", 4, False),
        ("with_macros", 15, False),
        ("with_broken_open_multiline_comments", -1, True),
    ]
)
def test_inject_header(file, expected_index, raises):
    resource_directory = f"{RESOURCE_DIR}/markdown/test_inject_header"
    test_file = f"{file}.md"
    test_path = f"{resource_directory}/{test_file}"
    temp_path = f"/tmp/{test_file}"
    shutil.copyfile(test_path, temp_path)
    header = main.DEFAULT_INPUTS["HEADER_TEMPLATE"]
    if raises:
        with pytest.raises(main.MultilineCommentIsOpenException):
            main.inject_header_before_first_line_of_content(temp_path, header)
    else:
        lines, injected_at_index = main.inject_header_before_first_line_of_content(temp_path, header)
        assert injected_at_index == expected_index
        assert lines[injected_at_index] == header
@pytest.mark.parametrize(
    "string,expected_dir,expected_space,expected_parents,raises",
    [
        ("tools/=foo->bar->baz", "tools/", "foo", ["bar", "baz"], False),
        ("tools/=foo->bar", "tools/", "foo", ["bar"], False),
        ("tools/=foo", "tools/", "foo", [], False),
        ("tools/=", "tools/", "", [], True),
        ("tools/", "", "", [], True),
        ("tools/=foo->", "tools/", "foo", [], True),
        ("=foo", "tools/", "foo", [], True),
    ]
)
def test__parse_parents_string(string, expected_dir, expected_space, expected_parents, raises):
    if raises:
        with pytest.raises(ValueError, match=r"^default_parents.+"):
            main._parse_parent_string(string)
    else:
        directory, space, parents = main._parse_parent_string(string)
        assert directory == expected_dir
        assert space == expected_space
        assert parents == expected_parents

@pytest.mark.parametrize(
    "string,expected_parents_count",
    [
        ("tools/=foo", 1),
        ("tools/=foo\n", 1),
        ("tools/=foo\ntools/=foo", 2),
        ("", 0),
        (None, 0)
    ]
)
def test_get_default_parents(string, expected_parents_count):
    parents = main.get_default_parents(string)
    assert len(parents) == expected_parents_count

@pytest.mark.parametrize(
    "cfg,expected_header",
    [
        (
            main.ParentCfg(directory="test",space="FOO",parents=["BAR", "BAZ"]),
            "<!-- Space: FOO -->\n<!-- Parent: BAR -->\n<!-- Parent: BAZ -->\n",
        ),
        (
            main.ParentCfg(directory="test",space="BAR",parents=["FOO"]),
            "<!-- Space: BAR -->\n<!-- Parent: FOO -->\n",
        ),
        (
            main.ParentCfg(directory="test",space="FOO",parents=[]),
            "<!-- Space: FOO -->\n",
        ),
    ]
)
def test_ParentCfg_get_header(cfg: main.ParentCfg, expected_header):
    assert cfg.get_header() == expected_header

@pytest.mark.parametrize(
  ids=("skip file with space mark header", "properly inject default headers"),
  argnames="tested_file_name, expected_file_name",
  argvalues=[
      ("0-input.md", "0-output.md"),
      ("1-input.md", "1-output.md"),
  ],
)
def test_inject_default_parents(monkeypatch, tested_file_name, expected_file_name):
    monkeypatch.setattr('mark2confluence.main.cfg', dot.dotify({"github": {"WORKSPACE": WORKSPACE}}))

    base_dir = f"{RESOURCE_DIR}/markdown/test_inject_default_parents"
    source_file_path = os.path.join(base_dir, tested_file_name)
    expected_file_path = os.path.join(base_dir, expected_file_name)
    parsed_file_dir = os.path.join(WORKSPACE, "tests", "foo")
    parsed_file_path = os.path.join(parsed_file_dir, "parsed_file.md")
    cfgs = [
        main.ParentCfg(directory="tests/foo/bar", space="FOO", parents=["BAZ"]),
        main.ParentCfg(directory="tests/foo/*", space="FOO", parents=["BAR"]),
        main.ParentCfg(directory="tests/*", space="FOO", parents=["BAZ"]),
        main.ParentCfg(directory="mark2confluence/", space="BOZ", parents=["BIZ"]),
    ]

    os.makedirs(parsed_file_dir, exist_ok=True)
    shutil.copy(source_file_path, parsed_file_path)

    main.inject_default_parents(parsed_file_path, cfgs)

    with open(parsed_file_path, "r") as f:
        parsed_file_content =  f.read()
    with open(expected_file_path, "r") as f:
        expected_file_content =  f.read()

    try:
        assert parsed_file_content == expected_file_content
    finally:
        shutil.rmtree(parsed_file_dir)


class _FakeProc:
  returncode = 0
  def communicate(self, timeout=None):
    return b"", b""


@pytest.mark.parametrize("action, expect_creds", [
  (main.ACTION_PUBLISH, True),
  (main.ACTION_DRY_RUN, True),
  (main.ACTION_VERIFY, False),
])
def test_publish_passes_credentials_via_env(monkeypatch, action, expect_creds):
  calls = {}
  def fake_popen(args, **kwargs):
    calls["args"] = args
    calls["env"] = kwargs["env"]
    return _FakeProc()
  monkeypatch.setattr("mark2confluence.main.subprocess.Popen", fake_popen)
  for var in ("MARK_PASSWORD", "MARK_USERNAME", "MARK_BASE_URL"):
    monkeypatch.delenv(var, raising=False)
  inputs = dict(main.DEFAULT_INPUTS)
  inputs.update({
    "ACTION": action,
    "CONFLUENCE_PASSWORD": "s3cr3t with 'quotes' and spaces",
    "CONFLUENCE_USERNAME": "bot@example.com",
    "CONFLUENCE_BASE_URL": "https://example.atlassian.net/wiki",
  })
  monkeypatch.setattr("mark2confluence.main.cfg", dot.dotify({"inputs": inputs}))

  ok, err = main.publish("/tmp/docs/page with spaces.md")

  assert ok and err is None
  # secrets never end up on the command line
  assert not any("s3cr3t" in a for a in calls["args"])
  assert not {"-p", "-u", "-b"} & set(calls["args"])
  # the path is passed as a single argument
  assert calls["args"][-2:] == ["-f", "/tmp/docs/page with spaces.md"]
  if expect_creds:
    assert calls["env"]["MARK_PASSWORD"] == "s3cr3t with 'quotes' and spaces"
    assert calls["env"]["MARK_USERNAME"] == "bot@example.com"
    assert calls["env"]["MARK_BASE_URL"] == "https://example.atlassian.net/wiki"
  else:
    assert "MARK_PASSWORD" not in calls["env"]
    assert "--compile-only" in calls["args"]


def _run_publish(monkeypatch, **inputs_override):
  calls = {}
  def fake_popen(args, **kwargs):
    calls["args"] = args
    return _FakeProc()
  monkeypatch.setattr("mark2confluence.main.subprocess.Popen", fake_popen)
  inputs = dict(main.DEFAULT_INPUTS)
  inputs.update(inputs_override)
  monkeypatch.setattr("mark2confluence.main.cfg", dot.dotify({"inputs": inputs}))
  main.publish("/tmp/docs/page.md")
  return calls["args"]


@pytest.mark.parametrize("action, expected", [
  (main.ACTION_PUBLISH, ["mark", "--log-level", "INFO", "publish", "-f", "/tmp/docs/page.md"]),
  (main.ACTION_DRY_RUN, ["mark", "--log-level", "INFO", "publish", "--dry-run", "-f", "/tmp/docs/page.md"]),
  (main.ACTION_VERIFY, ["mark", "--log-level", "INFO", "publish", "--compile-only", "-f", "/tmp/docs/page.md"]),
])
def test_publish_runs_the_publish_command(monkeypatch, action, expected):
  monkeypatch.delenv("MARK_LOG_LEVEL", raising=False)
  assert _run_publish(monkeypatch, ACTION=action) == expected


@pytest.mark.parametrize("provider", ["mermaid-go", "cloudscript", "mermaid-go --edit-lock"])
def test_publish_ignores_mermaid_provider(monkeypatch, provider):
  args = _run_publish(monkeypatch, MERMAID_PROVIDER=provider)
  assert not any("mermaid" in a for a in args)
  assert "--edit-lock" not in args


@pytest.mark.parametrize("provider, warns", [("", False), ("cloudscript", True), ("mermaid-go", True), ("mermaid-go --edit-lock", True)])
def test_validate_inputs_mermaid_provider_is_deprecated(monkeypatch, provider, warns):
  warnings = []
  monkeypatch.setattr("mark2confluence.main.logger.warning", warnings.append)
  inputs = dict(main.DEFAULT_INPUTS, MERMAID_PROVIDER=provider)
  monkeypatch.setattr("mark2confluence.main.cfg", dot.dotify({"inputs": inputs}))
  main.validate_inputs()
  assert bool(warnings) == warns


@pytest.mark.parametrize("input_level, env_level, expected", [
  ("debug", None, "DEBUG"),
  ("", "TRACE", "TRACE"),
  ("", "INFO --dry-run", "INFO"),  # invalid env value is ignored, LOGURU_LEVEL input default is used
  ("bogus", None, "INFO"),
])
def test_publish_log_level(monkeypatch, input_level, env_level, expected):
  if env_level is None:
    monkeypatch.delenv("MARK_LOG_LEVEL", raising=False)
  else:
    monkeypatch.setenv("MARK_LOG_LEVEL", env_level)
  args = _run_publish(monkeypatch, MARK_LOG_LEVEL=input_level)
  i = args.index("--log-level")
  assert args[i + 1] == expected
  assert "--dry-run" in args  # from the default ACTION, not from the env value
  assert args.count("--dry-run") == 1
