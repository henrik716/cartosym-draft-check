"""Run test cases against the implementations under test.

Each adapter returns an Outcome: what the implementation produced, or why it
could not produce anything (unsupported, error, crash).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "work"
SITE = Path(sys.prefix) / "Lib" / "site-packages"

# Windows access violation, reported by libCartoSym 0.0.1 on some inputs.
# On Linux and macOS a crash is a negative return code (killed by a signal).
CRASH_CODES = {-1073741819, 3221225477}

# By default the harness runs cs-canif from the `cartosym` pip package. To test
# a build from source instead, set CS_CANIF to the cs-canif executable and
# CS_CANIF_LIBDIRS to the folders holding its libraries (os.pathsep-separated).
CS_CANIF = os.environ.get("CS_CANIF")
CS_CANIF_LIBDIRS = os.environ.get("CS_CANIF_LIBDIRS", "")


@dataclass
class Outcome:
    status: str  # "ok", "unsupported", "error" or "crash"
    value: str | None = None
    detail: str = ""


def _write(name: str, content: str) -> Path:
    WORK.mkdir(exist_ok=True)
    path = WORK / name
    path.write_text(content, encoding="utf-8")
    return path


# --------------------------------------------------------------- libCartoSym

def _canif_env() -> dict[str, str]:
    env = dict(os.environ)
    if CS_CANIF:
        libs = [d for d in CS_CANIF_LIBDIRS.split(os.pathsep) if d]
    else:
        libs = [str(SITE / "ecrt" / "lib"), str(SITE / "cscql2" / "bin"), str(SITE / "cartosym" / "bin")]
    var = "PATH" if os.name == "nt" else "LD_LIBRARY_PATH"
    env[var] = os.pathsep.join(libs + [env.get(var, "")])
    return env


def _canif(*args: str) -> Outcome:
    exe = Path(CS_CANIF) if CS_CANIF else SITE / "cartosym" / "bin" / "cs-canif.exe"
    try:
        proc = subprocess.run(
            [str(exe), *args], capture_output=True, text=True, encoding="utf-8", errors="backslashreplace",
            env=_canif_env(), timeout=30,
        )
    except subprocess.TimeoutExpired:
        return Outcome("error", detail="timeout")
    out = (proc.stdout + proc.stderr).strip()
    if proc.returncode in CRASH_CODES or proc.returncode < 0:
        return Outcome("crash", detail=f"exit code {proc.returncode}")
    if proc.returncode != 0:
        return Outcome("error", detail=out or f"exit code {proc.returncode}")
    if out.startswith("Failed to parse"):
        return Outcome("unsupported", detail=out)
    if out.startswith("Unresolved expression"):
        return Outcome("ok", value="<unresolved>", detail=out)
    return Outcome("ok", value=out)


def libcartosym_eval(expression: str) -> Outcome:
    """Evaluate a CQL2-Text expression with `cs-canif eval`."""
    return _canif("eval", str(_write("expr.cql2", expression)))


def libcartosym_parse_style(style: str, fmt: str) -> Outcome:
    """Check a style parses, by converting it to CartoSym-CSS with `cs-canif convert`."""
    src = _write(f"style.{fmt}", style)
    dst = WORK / "style-out.cscss"
    dst.unlink(missing_ok=True)
    result = _canif("convert", str(src), str(dst))
    if result.status == "ok":
        return Outcome("ok", value="valid" if dst.exists() else "invalid", detail=result.value or "")
    return result


def _json_at(doc, pointer: str) -> Outcome:
    """The value at a JSON pointer such as `/stylingRules/0/symbolizer`, as JSON text."""
    try:
        for part in pointer.strip("/").split("/"):
            doc = doc[int(part)] if isinstance(doc, list) else doc[part]
    except (KeyError, IndexError, TypeError, ValueError):
        return Outcome("ok", value=f"(nothing at {pointer})")
    return Outcome("ok", value=json.dumps(doc))


def libcartosym_csjson_at(style: str, pointer: str) -> Outcome:
    """Convert a CartoSym-CSS style to CartoSym-JSON with `cs-canif convert`; the value at *pointer*."""
    src = _write("style.cscss", style)
    dst = WORK / "style-out.csjson"
    dst.unlink(missing_ok=True)
    result = _canif("convert", str(src), str(dst))
    if result.status != "ok":
        return result
    if not dst.exists():
        return Outcome("error", detail="no CartoSym-JSON written")
    return _json_at(json.loads(dst.read_text(encoding="utf-8")), pointer)


# ---------------------------------------------------------------- pycartosym

def pycartosym_csjson_at(style: str, pointer: str) -> Outcome:
    """Convert a CartoSym-CSS style to CartoSym-JSON with pycartosym; the value at *pointer*."""
    try:
        from pycartosym import Converter
        doc = Converter().cscss_to_csjson(style)
    except Exception as e:  # noqa: BLE001
        return Outcome("error", detail=f"{type(e).__name__}: {e}")
    return _json_at(doc, pointer)

def _cartosym_cli(*args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    exe = Path(sys.prefix) / ("Scripts" if os.name == "nt" else "bin") / "cartosym"
    return subprocess.run(
        [str(exe), *args],
        capture_output=True, text=True, env=env, timeout=60,
    )


def pycartosym_parse_expression(expression: str) -> Outcome:
    """pycartosym does not evaluate expressions; check it can parse them as CQL2."""
    try:
        from pycartosym import cql2
        cql2.parse_text(expression)
        return Outcome("ok", value="parsed")
    except Exception as exc:  # noqa: BLE001 - any parse failure counts
        return Outcome("unsupported", detail=f"{type(exc).__name__}: {exc}")


def pycartosym_to_json(expression: str) -> Outcome:
    """Convert a CQL2-Text expression to CQL2-JSON with pycartosym."""
    try:
        from pycartosym import cql2
        return Outcome("ok", value=cql2.to_cql2_json(cql2.parse_text(expression)))
    except Exception as exc:  # noqa: BLE001 - any parse failure counts
        return Outcome("unsupported", detail=f"{type(exc).__name__}: {exc}")


def pycartosym_validate_style(style: str, fmt: str) -> Outcome:
    """Validate a style against the CartoSym-CSS grammar or the CartoSym-JSON schema."""
    ext = {"cscss": "cscss", "csjson": "cs.json"}[fmt]
    path = _write(f"style.{ext}", style)
    proc = _cartosym_cli("validate", str(path))
    out = (proc.stdout + proc.stderr).strip()
    return Outcome("ok", value="valid" if proc.returncode == 0 else "invalid", detail=out)


# ------------------------------------------------------------ draft renderer

def _format(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return repr(value)
    return str(value)


def draft_eval(expression: str, json_expr=None, properties: dict | None = None, variables: dict | None = None,
               definitions: dict | None = None, system: dict | None = None, options: dict | None = None,
               selector: bool = False) -> Outcome:
    """Evaluate with the draft renderer (cartosym_draft, in this repository).

    Uses the case's CQL2-JSON when given, so the result does not depend on
    pycartosym's parser; otherwise converts the CQL2-Text with pycartosym.
    `options`: Options fields for this case, e.g. a behavior proposed in an open
    PR. `selector`: whether the expression, as a StylingRule `selector`, selects
    the feature (true or false), instead of its value.
    """
    from cartosym_draft.evaluate import Context, EvaluationError, evaluate, matches_selector
    from cartosym_draft.options import Options
    if json_expr is not None:
        expr = json_expr
    else:
        try:
            from pycartosym import cql2
            expr = cql2.to_cql2_json(cql2.parse_text(expression))
        except Exception as exc:  # noqa: BLE001 - any parse failure counts
            return Outcome("unsupported", detail=f"does not parse: {type(exc).__name__}: {exc}")
    try:
        ctx = Context(properties=properties or {}, system=system or {}, variables=variables or {},
                      definitions=definitions or {}, options=Options(**(options or {})))
        if selector:
            return Outcome("ok", value=_format(matches_selector(expr, ctx)))
        return Outcome("ok", value=_format(evaluate(expr, ctx)))
    except EvaluationError as exc:
        return Outcome("ok", value="<invalid>", detail=str(exc))
    except Exception as exc:  # noqa: BLE001 - a crash in the draft renderer is a finding
        return Outcome("error", detail=f"{type(exc).__name__}: {exc}")
