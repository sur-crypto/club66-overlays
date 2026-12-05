"""Authoritative broadcast engine state (spec §04, §08, §09).

The engine, not the dashboard, owns safety. Every command is applied here and
answered with an acknowledgement carrying the confirmed state version, so the
UI can show engine truth rather than an optimistic guess.

Rules enforced here:
- Audio and video buses are selected independently (§08).
- KILL_SOURCE replaces affected buses with safe content, purges buffered media
  from that source and blocks it until REAUTHORIZE_SOURCE (§09).
- STOP_ALL_OUTPUT latches the destination off; nothing but an authorized
  RESUME clears it, and automation can never do so (§09).
- In MANUAL mode the scheduler cannot change what is on air (§09).
- Emergency states force the sponsor layer off (§11B).
- Graphics (logo bug, artist cards) are an operator choice; STOP and KILL clear them.
- Artist names are per input; an artist card can only show for an input that has one.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Callable

SAFE_AUDIO = "safe:silence"
SAFE_VIDEO = "safe:slate"


class Mode(str, Enum):
    AUTO = "auto"
    MANUAL = "manual"


class Output(str, Enum):
    ON = "on"
    STOPPED_LATCHED = "stopped_latched"


class Origin(str, Enum):
    OPERATOR = "operator"
    SCHEDULER = "scheduler"
    EMERGENCY_CONSOLE = "emergency_console"
    SUPERVISOR = "supervisor"  # engine's own watchdog / fallback logic


class Op(str, Enum):
    SET_MODE = "set_mode"
    TAKE_SOURCE = "take_source"        # audio + video from one source (original mode)
    SELECT_AUDIO = "select_audio"
    SELECT_VIDEO = "select_video"
    MUTE_AUDIO = "mute_audio"
    CUT_VIDEO = "cut_video"
    KILL_SOURCE = "kill_source"
    REAUTHORIZE_SOURCE = "reauthorize_source"
    STOP_ALL_OUTPUT = "stop_all_output"
    RESUME = "resume"
    SPONSOR_LAYER = "sponsor_layer"
    GRAPHIC_ON = "graphic_on"           # value = graphic id
    GRAPHIC_OFF = "graphic_off"         # value = graphic id, or empty for all
    SET_ARTIST = "set_artist"           # source + value = artist name (empty clears)


# Ops that only an explicitly authorized operator may issue.
PRIVILEGED = {Op.STOP_ALL_OUTPUT, Op.RESUME, Op.KILL_SOURCE, Op.REAUTHORIZE_SOURCE}
# Ops that change what is on air (blocked for the scheduler in MANUAL mode).
ON_AIR = {Op.TAKE_SOURCE, Op.SELECT_AUDIO, Op.SELECT_VIDEO, Op.SPONSOR_LAYER, Op.GRAPHIC_ON, Op.GRAPHIC_OFF}


@dataclass(frozen=True)
class Command:
    op: Op
    origin: Origin
    actor: str
    idempotency_key: str
    authorized: bool = False          # set by the auth layer, never by the client
    source: str | None = None
    value: str | None = None          # mode name, sponsor campaign id, etc.
    reason: str = ""


@dataclass(frozen=True)
class EngineState:
    version: int = 0
    mode: Mode = Mode.AUTO
    output: Output = Output.ON
    audio_bus: str = SAFE_AUDIO
    video_bus: str = SAFE_VIDEO
    sponsor_campaign: str | None = None
    killed_sources: frozenset[str] = frozenset()
    graphics: frozenset[str] = frozenset()
    artists: tuple[tuple[str, str], ...] = ()     # (source, artist name), sorted

    def artist(self, source: str) -> str | None:
        return dict(self.artists).get(source)

    @property
    def emergency(self) -> bool:
        return self.output is Output.STOPPED_LATCHED


@dataclass(frozen=True)
class Ack:
    accepted: bool
    state: EngineState
    reason: str = ""
    duplicate: bool = False


@dataclass
class Engine:
    """Applies commands to state. Media side effects go through `media` hooks."""

    state: EngineState = field(default_factory=EngineState)
    purge_buffer: Callable[[str], None] = lambda source: None
    audit: Callable[[Command, EngineState, EngineState, Ack], None] = lambda *a: None
    _seen: dict[str, Ack] = field(default_factory=dict)

    def apply(self, cmd: Command) -> Ack:
        if cmd.idempotency_key in self._seen:
            prior = self._seen[cmd.idempotency_key]
            return replace(prior, duplicate=True)

        before = self.state
        ack = self._decide(cmd)
        if ack.accepted:
            self.state = replace(ack.state, version=before.version + 1)
            ack = replace(ack, state=self.state)
        self._seen[cmd.idempotency_key] = ack
        self.audit(cmd, before, self.state, ack)
        return ack

    # ------------------------------------------------------------------ rules
    def _reject(self, reason: str) -> Ack:
        return Ack(False, self.state, reason)

    def _decide(self, cmd: Command) -> Ack:
        s = self.state

        if cmd.op in PRIVILEGED and not cmd.authorized:
            return self._reject("not authorized")
        if cmd.op in PRIVILEGED and cmd.origin is Origin.SCHEDULER:
            return self._reject("scheduler may not issue safety commands")
        if cmd.op is Op.SET_MODE and cmd.origin is not Origin.OPERATOR:
            return self._reject("only an operator may change automation mode")

        if s.output is Output.STOPPED_LATCHED and cmd.op not in {Op.RESUME, Op.KILL_SOURCE, Op.MUTE_AUDIO, Op.CUT_VIDEO, Op.SET_MODE, Op.GRAPHIC_OFF, Op.SET_ARTIST}:
            return self._reject("output stopped: explicit authorized RESUME required")

        if cmd.op in ON_AIR and cmd.origin is Origin.SCHEDULER and s.mode is Mode.MANUAL:
            return self._reject("manual mode: scheduler may not change programme")

        if cmd.op in {Op.TAKE_SOURCE, Op.SELECT_AUDIO, Op.SELECT_VIDEO} and cmd.source in s.killed_sources:
            return self._reject(f"source {cmd.source} is killed until reauthorized")

        match cmd.op:
            case Op.SET_MODE:
                return Ack(True, replace(s, mode=Mode(cmd.value)))
            case Op.TAKE_SOURCE:
                return Ack(True, replace(s, audio_bus=cmd.source, video_bus=cmd.source))
            case Op.SELECT_AUDIO:
                return Ack(True, replace(s, audio_bus=cmd.source))
            case Op.SELECT_VIDEO:
                return Ack(True, replace(s, video_bus=cmd.source))
            case Op.MUTE_AUDIO:
                return Ack(True, replace(s, audio_bus=SAFE_AUDIO))
            case Op.CUT_VIDEO:
                return Ack(True, replace(s, video_bus=SAFE_VIDEO))
            case Op.KILL_SOURCE:
                if not cmd.source:
                    return self._reject("source required")
                self.purge_buffer(cmd.source)
                return Ack(True, replace(
                    s,
                    audio_bus=SAFE_AUDIO if s.audio_bus == cmd.source else s.audio_bus,
                    video_bus=SAFE_VIDEO if s.video_bus == cmd.source else s.video_bus,
                    killed_sources=s.killed_sources | {cmd.source},
                    sponsor_campaign=None,
                    graphics=frozenset(),
                    mode=Mode.MANUAL,
                ))
            case Op.REAUTHORIZE_SOURCE:
                return Ack(True, replace(s, killed_sources=s.killed_sources - {cmd.source}))
            case Op.STOP_ALL_OUTPUT:
                return Ack(True, replace(
                    s, output=Output.STOPPED_LATCHED, audio_bus=SAFE_AUDIO,
                    video_bus=SAFE_VIDEO, sponsor_campaign=None, mode=Mode.MANUAL, graphics=frozenset(),
                ))
            case Op.RESUME:
                if s.output is not Output.STOPPED_LATCHED:
                    return self._reject("output is not stopped")
                # Resumes the destination on safe content only; no source is restored.
                return Ack(True, replace(s, output=Output.ON))
            case Op.SPONSOR_LAYER:
                if cmd.value and s.emergency:
                    return self._reject("sponsor layer unavailable during emergency")
                return Ack(True, replace(s, sponsor_campaign=cmd.value or None))
            case Op.GRAPHIC_ON:
                if not cmd.value:
                    return self._reject("graphic id required")
                if cmd.value.startswith("card:") and not s.artist(cmd.value[5:]):
                    return self._reject(f"no artist name set for {cmd.value[5:]}")
                return Ack(True, replace(s, graphics=s.graphics | {cmd.value}))
            case Op.SET_ARTIST:
                if not cmd.source:
                    return self._reject("source required")
                name = (cmd.value or "").strip()[:80]
                names = dict(s.artists)
                if name:
                    names[cmd.source] = name
                else:
                    names.pop(cmd.source, None)
                graphics = s.graphics if name else s.graphics - {f"card:{cmd.source}"}
                return Ack(True, replace(s, artists=tuple(sorted(names.items())), graphics=graphics))
            case Op.GRAPHIC_OFF:
                return Ack(True, replace(s, graphics=s.graphics - {cmd.value} if cmd.value else frozenset()))
        return self._reject(f"unknown op {cmd.op}")
