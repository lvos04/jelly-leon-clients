"""Veiligheidsregels voor de fork-eigen workflows (ADR-0002, ADR-0006): statisch, op de echte bestanden.

De controles gelden voor beide workflowmappen. Ze bewaken publicatierechten, het aanmaken van reviewbranches
en het gebruik van geheimen en caches bij onbeoordeelde upstream-code.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from clients_common import DEFAULT_REPO_ROOT

GITHUB = Path(DEFAULT_REPO_ROOT) / ".github" / "workflows"
FORGEJO = Path(DEFAULT_REPO_ROOT) / ".forgejo" / "workflows"
WORKFLOWS = [path for directory in (GITHUB, FORGEJO) for pattern in ("*.yml", "*.yaml")
             for path in sorted(directory.glob(pattern))]
SHA_PIN_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_./-]+)?@[0-9a-f]{40}$")
CLIENT_WORKFLOWS = {"clients-android.yml", "clients-androidtv.yml", "clients-desktop.yml", "clients-swiftfin.yml"}
SYNC_ONE = "clients-upstream-sync-een.yml"
SYNC_ALL = "clients-upstream-sync.yml"
# Alleen deze jobs mogen schrijven, en alleen `contents` (een sync/<client>-<tag>-branch maken).
WRITE_ALLOWED = {(SYNC_ONE, "sync")} | {(SYNC_ALL, f"sync-{c}") for c in ("android", "androidtv", "desktop",
                                                                         "swiftfin")}
FORBIDDEN_COMMANDS = [
    (re.compile(r"\bgit\s+push\b[^\n]*(--force|--force-with-lease|\s-f\b|\s\+)"), "force-push"),
    (re.compile(r"\bgit\s+merge\b"), "samenvoegen"),
    (re.compile(r"\bgit\s+tag\b"), "tag maken"),
    (re.compile(r"\bgh\s+(release|pr|api)\b"), "release/PR/API via gh"),
    (re.compile(r"\bdocker\s+(push|login)\b"), "image publiceren"),
    (re.compile(r"\bfastlane\b"), "fastlane (upstream-publicatiepad)"),
    (re.compile(r"\bgradlew?\b[^\n]*\b(publish|bundleRelease|assembleRelease)\b"), "release-build/publicatie"),
]


def load(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), path.name
    return data


def triggers(data: dict) -> dict:
    # PyYAML (YAML 1.1) leest de sleutel `on` als True.
    value = data.get("on", data.get(True))
    if isinstance(value, str):
        return {value: None}
    if isinstance(value, list):
        return dict.fromkeys(value)
    return value or {}


def steps(data: dict):
    for job_id, job in (data.get("jobs") or {}).items():
        for step in job.get("steps") or []:
            yield job_id, job, step


def code_only(text: str) -> str:
    """Workflowtekst zonder commentaarregels (daar staat juist uitgelegd wat er níet gebeurt)."""
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


@pytest.fixture(params=[GITHUB, FORGEJO], ids=["github", "forgejo"])
def workflow_dir(request) -> Path:
    return request.param


def all_code(workflow_dir: Path) -> dict[str, str]:
    return {p.name: code_only(p.read_text(encoding="utf-8")) for p in WORKFLOWS if p.parent == workflow_dir}


def test_alleen_eigen_clients_workflows_in_de_root(workflow_dir):
    names = {p.name for p in WORKFLOWS if p.parent == workflow_dir}
    assert names, "geen workflows gevonden"
    assert all(n.startswith("clients-") for n in names), names
    verwacht = CLIENT_WORKFLOWS | {SYNC_ONE, SYNC_ALL, "clients-forkregels.yml", "clients-compat.yml"}
    if workflow_dir == FORGEJO:
        verwacht.remove("clients-swiftfin.yml")  # De simulator heeft macOS nodig.
    assert names == verwacht


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_acties_op_commit_sha_gepind(path):
    data = load(path)
    for job_id, job in data["jobs"].items():
        if "uses" in job:  # herbruikbare workflow
            assert job["uses"].startswith(f"./{path.parent.parent.name}/workflows/clients-"), (path.name, job_id)
            assert (path.parent.parent.parent / job["uses"]).is_file(), (path.name, job_id)
            assert "secrets" not in job, f"{path.name}:{job_id} geeft geheimen door"
    for job_id, _job, step in steps(data):
        uses = step.get("uses")
        if uses:
            if path.parent == FORGEJO:
                uses = uses.removeprefix("https://code.forgejo.org/").removeprefix("https://github.com/")
            assert SHA_PIN_RE.match(uses), f"{path.name}:{job_id}: '{uses}' niet op een commit-SHA gepind"


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_minimale_rechten_en_schrijven_alleen_in_de_syncjob(path):
    data = load(path)
    assert data.get("permissions") == {"contents": "read"}, f"{path.name}: workflowrechten niet minimaal"
    for job_id, job in data["jobs"].items():
        perms = job.get("permissions")
        if perms is None:
            continue
        assert isinstance(perms, dict), f"{path.name}:{job_id}: rechten als tekst ({perms!r})"
        writes = {k for k, v in perms.items() if v == "write"}
        if (path.name, job_id) in WRITE_ALLOWED:
            assert writes <= {"contents"}, f"{path.name}:{job_id}: meer dan contents: write ({writes})"
        else:
            assert not writes, f"{path.name}:{job_id}: schrijfrechten {writes} niet toegestaan"


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_geen_geheimen_en_geen_gevaarlijke_triggers(path):
    text = path.read_text(encoding="utf-8")
    assert "secrets." not in text and "secrets:" not in text, f"{path.name} gebruikt geheimen"
    assert "pull_request_target" not in text, f"{path.name}: pull_request_target draait vreemde code met rechten"
    assert "workflow_run" not in triggers(load(path)), f"{path.name}: workflow_run-trigger"


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_geen_publicatie_samenvoegen_of_force_push(path):
    code = code_only(path.read_text(encoding="utf-8"))
    for pattern, what in FORBIDDEN_COMMANDS:
        assert not pattern.search(code), f"{path.name}: verboden actie ({what})"


def test_alleen_de_syncstap_pusht_en_alleen_een_nieuwe_syncbranch(workflow_dir):
    pushers = {name for name, code in all_code(workflow_dir).items() if re.search(r"\bgit\b[^\n]*\bpush\b", code)}
    assert pushers == {SYNC_ONE}
    data = load(workflow_dir / SYNC_ONE)
    push_steps = [s for _j, _job, s in steps(data) if re.search(r"\bgit\b[^\n]*\bpush\b", s.get("run") or "")]
    assert len(push_steps) == 1
    run = push_steps[0]["run"]
    assert 'case "$BRANCH" in sync/*)' in run, "branchnaam niet tot sync/* beperkt"
    assert 'push origin "HEAD:refs/heads/$BRANCH"' in run
    assert "ls-remote --exit-code --heads" in run, "bestaande syncbranch wordt niet eerst gecontroleerd"
    assert '[ "$rc" -eq 2 ]' in run, "push hoort alleen te gebeuren als de branch aantoonbaar niet bestaat"
    assert "github.token" in str(push_steps[0].get("env")), "token hoort alleen in de pushstap"
    # wacht_op_review geeft de bestaande branch door voor forkregels + client-CI, maar pusht nooit (KLEIN-100 B-2)
    assert push_steps[0].get("if") == ("steps.sync.outputs.resultaat == 'gesynchroniseerd' && "
                                       "steps.sync.outputs.branch != ''")
    sync_run = next(s["run"] for _j, _job, s in steps(data) if s.get("id") == "sync")
    assert 'echo "resultaat=$resultaat" >> "$GITHUB_OUTPUT"' in sync_run
    assert '"$resultaat" = "wacht_op_review"' in sync_run and "::warning::" in sync_run
    assert "$(lees bestaande_commit)" in sync_run and "$(lees bestaande_datum)" in sync_run


PIJP_RE = re.compile(r"(?<!\|)\|(?!\|)")
PIPEFAIL_RE = re.compile(r"^\s*set -[a-z]*o pipefail\b", re.MULTILINE)
TOKENVRIJE_SHELL = ("env -u FORGEJO_TOKEN -u GITHUB_TOKEN -u GITEA_TOKEN -u ACTIONS_RUNTIME_TOKEN "
                    "bash --noprofile --norc -eo pipefail {0}")


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_pijp_in_een_stap_maskeert_geen_fout(path):
    """Zonder pipefail telt alleen de exitcode van het laatste commando: `python3 … | tee` blijft dan groen, ook als
    python3 faalt (KLEIN-100 B-1). Standaard draait een stap als `bash -e {0}`; `shell: bash` = `bash -eo pipefail`."""
    data = load(path)
    for job_id, job, step in steps(data):
        run = code_only(str(step.get("run") or ""))
        if not PIJP_RE.search(run):
            continue
        shell = (step.get("shell") or ((job.get("defaults") or {}).get("run") or {}).get("shell")
                 or ((data.get("defaults") or {}).get("run") or {}).get("shell"))
        assert shell == "bash" or (path.parent == FORGEJO and shell == TOKENVRIJE_SHELL) or PIPEFAIL_RE.search(run), (
            f"{path.name}:{job_id}: stap '{step.get('name')}' gebruikt een pijp zonder pipefail")


@pytest.mark.parametrize("path", sorted(FORGEJO.glob("*.yml")), ids=lambda p: p.name)
def test_forgejo_shellstappen_verwijderen_automatische_tokens(path):
    data = load(path)
    assert data["defaults"]["run"]["shell"] == TOKENVRIJE_SHELL
    for job_id, job, step in steps(data):
        if "run" in step:
            assert "shell" not in step and "shell" not in job.get("defaults", {}).get("run", {}), (path.name, job_id)


COMPAT_CLIENT_RE = re.compile(r'--client\s+(?:"([a-z]+)=([^"\n]+)"|([a-z]+)=(\S+))')


def test_compat_clientmappen_bestaan(workflow_dir):
    """Een verplaatste clientmap (Swiftfin 1.7.1: PreferencesView) mag de routevergelijking niet ongemerkt breken."""
    root = Path(DEFAULT_REPO_ROOT)
    runs = "\n".join(str(s.get("run") or "") for _j, _job, s in steps(load(workflow_dir / "clients-compat.yml")))
    clients = [(m[0] or m[2], m[1] or m[3]) for m in COMPAT_CLIENT_RE.findall(runs)]
    assert {c for c, _paden in clients} == {"android", "androidtv", "swiftfin"}, clients
    ontbrekend = [p for _c, paden in clients for p in paden.split(",") if not (root / p).is_dir()]
    assert not ontbrekend, f"clients-compat.yml: --client-map(pen) bestaan niet: {ontbrekend}"


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_checkout_zonder_opgeslagen_token(path):
    for job_id, _job, step in steps(load(path)):
        if str(step.get("uses", "")).startswith("actions/checkout@"):
            assert (step.get("with") or {}).get("persist-credentials") is False, (
                f"{path.name}:{job_id}: checkout bewaart het token in de git-config")


@pytest.mark.parametrize("path", [p for p in WORKFLOWS if p.name in CLIENT_WORKFLOWS |
                                  {"clients-forkregels.yml", "clients-compat.yml"}], ids=lambda p: p.name)
def test_clientworkflows_zijn_aanroepbaar_voor_een_syncbranch(path):
    name = path.name
    data = load(path)
    call = triggers(data).get("workflow_call") or {}
    assert "ref" in (call.get("inputs") or {}), f"{name}: geen input 'ref'"
    checkouts = [s for _j, _job, s in steps(data) if str(s.get("uses", "")).startswith("actions/checkout@")]
    assert checkouts and all((s.get("with") or {}).get("ref") == "${{ inputs.ref }}" for s in checkouts)


def test_onbeoordeelde_upstream_code_schrijft_geen_cache():
    """Syncbranch-builds draaien in de cache-scope van de aanroepende (standaard)branch: alleen lezen."""
    for name in ("clients-android.yml", "clients-androidtv.yml"):
        gradle = [s for _j, _job, s in steps(load(GITHUB / name))
                  if str(s.get("uses", "")).startswith("gradle/actions/setup-gradle@")]
        assert len(gradle) == 1, name
        assert "inputs.ref != ''" in str((gradle[0].get("with") or {}).get("cache-read-only")), name
    caches = [s for _j, _job, s in steps(load(GITHUB / "clients-swiftfin.yml"))
              if str(s.get("uses", "")).startswith("actions/cache")]
    schrijvend = [s for s in caches if str(s["uses"]).startswith("actions/cache@")]
    # ook niet bij een gewone push naar een syncbranch (dan is inputs.ref leeg; KLEIN-100 V2)
    assert schrijvend and all(s.get("if") == "inputs.ref == '' && !startsWith(github.ref, 'refs/heads/sync/')"
                              for s in schrijvend)
    lezend = [s for s in caches if str(s["uses"]).startswith("actions/cache/restore@")]
    assert lezend and all(s.get("if") == "inputs.ref != '' || startsWith(github.ref, 'refs/heads/sync/')"
                          for s in lezend)
    for name in CLIENT_WORKFLOWS | {"clients-forkregels.yml", SYNC_ONE, SYNC_ALL}:
        for _j, _job, step in steps(load(GITHUB / name)):
            uses = str(step.get("uses", ""))
            if uses.startswith(("actions/cache@", "actions/cache/save@")):
                assert name == "clients-swiftfin.yml", f"{name}: onverwachte schrijvende cache"


def test_forgejo_android_valideert_de_wrappers_en_gebruikt_geen_gedeelde_cache():
    for path in FORGEJO.glob("*.yml"):
        acties = [s.get("uses", "") for _, _, s in steps(load(path))]
        assert not any("actions/cache" in actie or "setup-gradle" in actie for actie in acties), path
        if path.name in APP_ID_CHECKS:
            assert any("gradle/actions/wrapper-validation@" in actie for actie in acties), path


def test_forgejo_sync_weigert_een_gelijktijdig_aangemaakte_branch(tmp_path, monkeypatch):
    """De hook ziet de actuele remote ref, ook als ls-remote eerder een vrije naam meldde."""
    from conftest import git

    branch = "sync/proef"
    monkeypatch.setenv("BRANCH", branch)
    hookmap = tmp_path / "hooks"
    hookmap.mkdir()
    hook = hookmap / "pre-push"
    shutil.copyfile(Path(DEFAULT_REPO_ROOT) / "tools/clients/sync-hooks/pre-push", hook)
    hook.chmod(0o755)
    git(tmp_path, "init", "--bare", "origin.git")
    git(tmp_path, "init", "werk")
    werk = tmp_path / "werk"
    git(werk, "remote", "add", "origin", str(tmp_path / "origin.git"))
    git(werk, "commit", "--allow-empty", "-m", "Eerste proefcommit")
    ref = f"refs/heads/{branch}"
    push = ("-c", f"core.hooksPath={hookmap}", "push", "origin", f"HEAD:{ref}")
    git(werk, *push)
    eerste = git(werk, "rev-parse", "HEAD")
    git(werk, "commit", "--allow-empty", "-m", "Tweede proefcommit")
    poging = subprocess.run(["git", *push], cwd=werk, text=True, capture_output=True, check=False)
    assert poging.returncode != 0 and "Sync geweigerd" in poging.stderr, poging.stderr
    assert git(tmp_path / "origin.git", "rev-parse", ref) == eerste


def test_upstream_sync_roept_ci_aan_zonder_rechten_of_geheimen(workflow_dir):
    data = load(workflow_dir / SYNC_ALL)
    assert set(triggers(data)) == {"schedule", "workflow_dispatch"}
    assert data.get("concurrency", {}).get("cancel-in-progress") is False
    for job_id, job in data["jobs"].items():
        if job_id.startswith(("forkregels-", "ci-")):
            client = job_id.split("-", 1)[1]
            assert job.get("needs") == f"sync-{client}"
            assert job.get("if") == f"needs.sync-{client}.outputs.branch != ''"
            assert "permissions" not in job and "secrets" not in job
            assert job["with"]["ref"] == f"${{{{ needs.sync-{client}.outputs.branch }}}}"


def test_forgejo_dispatchkeuze_overschrijft_de_aanroep_per_client_niet():
    aanroeper = load(FORGEJO / SYNC_ALL)
    ontvangen = triggers(load(FORGEJO / SYNC_ONE))["workflow_call"]["inputs"]
    keuze = triggers(aanroeper)["workflow_dispatch"]["inputs"]
    assert set(ontvangen).isdisjoint(keuze)
    for client in ("android", "androidtv", "desktop", "swiftfin"):
        job = aanroeper["jobs"][f"sync-{client}"]
        assert job["if"] == ("(github.event.inputs.client || 'alle') == 'alle' || "
                             f"github.event.inputs.client == '{client}'")
        argumenten = job["with"]
        assert set(argumenten) == set(ontvangen)
        assert argumenten["sync_client"] == client
        assert argumenten["sync_tag"] == ("${{ github.event.inputs.client == '" + client +
                                         "' && github.event.inputs.tag || '' }}")


APP_ID_CHECKS = {
    "clients-android.yml": ("bouwmap android app/build --verwacht debug,release",
                            ["processLibreReleaseResources", "processProprietaryReleaseResources"]),
    "clients-androidtv.yml": ("bouwmap androidtv app/build --verwacht debug,release", ["processReleaseResources"]),
}


@pytest.mark.parametrize("name", sorted(APP_ID_CHECKS))
def test_android_ci_controleert_de_eigen_app_identiteit_met_aapt2(name, workflow_dir):
    """JLC-0002/0003: elke Android-run bewijst met aapt2 pakketnaam/app_id/authorities voor debug én release."""
    data = load(workflow_dir / name)
    runs = [str(s.get("run") or "") for _j, _job, s in steps(data)]
    aanroep, taken = APP_ID_CHECKS[name]
    gradle = [i for i, r in enumerate(runs) if "./gradlew" in r]
    check = [i for i, r in enumerate(runs) if "app_identiteit.py bouwmap" in r]
    assert len(gradle) == 1 and len(check) == 1 and check[0] > gradle[0], name
    assert all(t in runs[gradle[0]] for t in taken), f"{name}: release-resources worden niet gelinkt"
    assert aanroep in runs[check[0]], name
    # contract 1.3 §1.1 besluit 1 (C1.3-JLC-02): ook tegen de gemeten waarden van de officiële app, debug én release
    client = aanroep.split()[1]
    vergelijk = [i for i, r in enumerate(runs) if "app_identiteit.py vergelijk" in r]
    assert len(vergelijk) == 1 and vergelijk[0] > gradle[0], name
    assert f"vergelijk {client} app/build" in runs[vergelijk[0]] and "--officieel-map" in runs[vergelijk[0]], name
    assert "--verwacht debug,release" in runs[vergelijk[0]] and "--geen-download" not in runs[vergelijk[0]], name
    for trigger in ("push", "pull_request"):
        assert "tools/clients/app_identiteit.*" in triggers(data)[trigger]["paths"], (name, trigger)


def test_forkregels_controleert_de_app_identiteit_in_de_bron(workflow_dir):
    runs = [str(s.get("run") or "") for _j, _job, s in steps(load(workflow_dir / "clients-forkregels.yml"))]
    assert any("tools/clients/app_identiteit.py bron" in r for r in runs)


def test_swiftfin_ci_controleert_de_bundle_id_in_debug_en_release():
    data = load(GITHUB / "clients-swiftfin.yml")
    runs = [str(s.get("run") or "") for _j, _job, s in steps(data)]
    check = [r for r in runs if "app_identiteit.py xcode" in r]
    assert len(check) == 1
    assert "--plist" in check[0] and "-showBuildSettings -json" in check[0]
    assert "for configuratie in Debug Release" in check[0]
    assert "instellingen-Debug.json" in check[0] and "instellingen-Release.json" in check[0]
    assert runs.index(check[0]) > next(i for i, r in enumerate(runs) if "xcodebuild build" in r)
