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
- Visual programming (Visual Programming addendum 02, 05): the visual player follows a
  visual mode (auto, curated or manual). Only an operator changes the mode, the collection
  or the hold; automation may only advance the player in auto/curated mode while not held.
  An operator's cue is a manual override that stays latched until the mode is set back.
  The supervisor may always clear a clip whose rights or readiness lapsed (VISUAL_BLOCK).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Callable

SAFE_AUDIO = "safe:silence"
SAFE_VIDEO = "safe:slate"
VISUAL_PLAYER = "visual:player"


class VisualMode(str, Enum):
    AUTO = "auto"          # selector picks eligible clips from the cleared pool
    CURATED = "curated"    # an assigned collection, sequenced by the engine
    MANUAL = "manual"      # the operator picks; nothing changes on its own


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
    VISUAL_MODE = "visual_mode"         # value = auto | curated | manual (operator only)
    VISUAL_COLLECTION = "visual_collection"  # value = collection id for curated mode (operator only)
    VISUAL_HOLD = "visual_hold"         # freeze the current clip until released (operator only)
    VISUAL_RELEASE = "visual_release"
    VISUAL_SKIP = "visual_skip"         # operator: move on now; the worker fills value/next_asset with its selection
    VISUAL_CUE = "visual_cue"           # operator: play this asset now; latches manual mode
    VISUAL_PLAY = "visual_play"         # automation: value = asset now playing, next_asset = asset queued next
    VISUAL_BLOCK = "visual_block"       # supervisor: clear a clip that lost its rights or readiness
    PREVIEW_SOURCE = "preview_source"   # source = input to put on the preview bus (empty clears); never on air
    TAKE_PREVIEW = "take_preview"       # put the preview on programme; the worker fills source and value (how)


# Ops that only an explicitly authorized operator may issue.
PRIVILEGED = {Op.STOP_ALL_OUTPUT, Op.RESUME, Op.KILL_SOURCE, Op.REAUTHORIZE_SOURCE}
# Ops that change what is on air (blocked for the scheduler in MANUAL mode).
ON_AIR = {Op.TAKE_SOURCE, Op.TAKE_PREVIEW, Op.SELECT_AUDIO, Op.SELECT_VIDEO, Op.SPONSOR_LAYER, Op.GRAPHIC_ON, Op.GRAPHIC_OFF,
          Op.VISUAL_SKIP, Op.VISUAL_CUE, Op.VISUAL_PLAY}
OPERATOR_ONLY = {Op.SET_MODE, Op.VISUAL_MODE, Op.VISUAL_COLLECTION, Op.VISUAL_HOLD, Op.VISUAL_RELEASE,
                 Op.VISUAL_SKIP, Op.VISUAL_CUE}
# Allowed while output is stopped: they cannot put anything on air.
WHILE_STOPPED = {Op.PREVIEW_SOURCE, Op.RESUME, Op.KILL_SOURCE, Op.MUTE_AUDIO, Op.CUT_VIDEO, Op.SET_MODE, Op.GRAPHIC_OFF, Op.SET_ARTIST,
                 Op.VISUAL_MODE, Op.VISUAL_COLLECTION, Op.VISUAL_HOLD, Op.VISUAL_RELEASE, Op.VISUAL_BLOCK}


@dataclass(frozen=True)
class Command:
    op: Op
    origin: Origin
    actor: str
    idempotency_key: str
    authorized: bool = False          # set by the auth layer, never by the client
    source: str | None = None
    value: str | None = None          # mode name, sponsor campaign id, etc.
    next_asset: str | None = None     # VISUAL_PLAY / VISUAL_SKIP: the clip queued after `value`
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
    visual_mode: VisualMode = VisualMode.AUTO
    visual_collection: str | None = None
    visual_hold: bool = False
    visual_current: str | None = None             # asset id the visual player is showing
    visual_next: str | None = None                # asset id queued next (shown in Master Control)
    preview: str | None = None                    # source id on the preview bus (shared by every console)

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
        if len(self._seen) > 5000:              # duplicates only ever arrive within seconds: keep the recent ones
            for k in list(self._seen)[:1000]:
                del self._seen[k]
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
        # The programme timeline (scheduler) may set the visual mode and collection for a visual slot,
        # but never to Manual, never over an operator's Manual lock, and never in engine MANUAL mode.
        timeline_visual = (cmd.op in (Op.VISUAL_MODE, Op.VISUAL_COLLECTION) and cmd.origin is Origin.SCHEDULER
                           and cmd.value != VisualMode.MANUAL.value)
        if timeline_visual and (s.mode is Mode.MANUAL or s.visual_mode is VisualMode.MANUAL):
            return self._reject("visuals are under manual control")
        if cmd.op in OPERATOR_ONLY and cmd.origin is not Origin.OPERATOR and not timeline_visual:
            return self._reject("only an operator may do this")
        if cmd.op in (Op.VISUAL_PLAY, Op.VISUAL_BLOCK) and cmd.origin is not Origin.SUPERVISOR:
            return self._reject("visual automation only")

        if s.output is Output.STOPPED_LATCHED and cmd.op not in WHILE_STOPPED:
            return self._reject("output stopped: explicit authorized RESUME required")

        if cmd.op in ON_AIR and cmd.origin is Origin.SCHEDULER and s.mode is Mode.MANUAL:
            return self._reject("manual mode: scheduler may not change programme")

        if cmd.op in {Op.TAKE_SOURCE, Op.TAKE_PREVIEW, Op.SELECT_AUDIO, Op.SELECT_VIDEO} and cmd.source in s.killed_sources:
            return self._reject(f"source {cmd.source} is killed until reauthorized")
        if cmd.op in {Op.VISUAL_SKIP, Op.VISUAL_CUE, Op.VISUAL_PLAY} and VISUAL_PLAYER in s.killed_sources:
            return self._reject("visual player is killed until reauthorized")

        match cmd.op:
            case Op.SET_MODE:
                return Ack(True, replace(s, mode=Mode(cmd.value)))
            case Op.TAKE_SOURCE:
                return Ack(True, replace(s, audio_bus=cmd.source, video_bus=cmd.source))
            case Op.PREVIEW_SOURCE:
                return Ack(True, replace(s, preview=cmd.source or None))
            case Op.TAKE_PREVIEW:
                # value says how this kind of input goes to air (decided by the worker from what the input carries):
                #   av: picture and sound · picture: picture only (VJ) · sound+visuals: sound, visual player as picture
                #   safe: the slate and silence
                if not cmd.source:
                    return self._reject("nothing on preview")
                if cmd.value == "safe":
                    return Ack(True, replace(s, audio_bus=SAFE_AUDIO, video_bus=SAFE_VIDEO))
                if cmd.value == "picture":
                    return Ack(True, replace(s, video_bus=cmd.source))
                if cmd.value == "sound+visuals":
                    if VISUAL_PLAYER in s.killed_sources:
                        return self._reject("visual player is killed until reauthorized")
                    return Ack(True, replace(s, audio_bus=cmd.source, video_bus=VISUAL_PLAYER))
                if cmd.value == "av":
                    return Ack(True, replace(s, audio_bus=cmd.source, video_bus=cmd.source))
                return self._reject(f"cannot take {cmd.source}")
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
                if cmd.source == VISUAL_PLAYER:     # visual-only kill: music and other sources untouched
                    return Ack(True, replace(
                        s, video_bus=SAFE_VIDEO if s.video_bus == cmd.source else s.video_bus,
                        killed_sources=s.killed_sources | {cmd.source},
                        visual_current=None, visual_next=None, visual_mode=VisualMode.MANUAL))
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
            case Op.VISUAL_MODE:
                try:
                    vm = VisualMode(cmd.value)
                except ValueError:
                    return self._reject(f"unknown visual mode {cmd.value}")
                if vm is VisualMode.CURATED and not s.visual_collection:
                    return self._reject("assign a collection before curated mode")
                return Ack(True, replace(s, visual_mode=vm))
            case Op.VISUAL_COLLECTION:
                if not cmd.value:
                    return self._reject("collection required")
                return Ack(True, replace(s, visual_collection=cmd.value))
            case Op.VISUAL_HOLD:
                return Ack(True, replace(s, visual_hold=True))
            case Op.VISUAL_RELEASE:
                return Ack(True, replace(s, visual_hold=False))
            case Op.VISUAL_SKIP:
                if s.visual_mode is VisualMode.MANUAL:
                    return self._reject("manual visuals: cue a clip instead")
                # Allowed while held: the hold stays on the new clip.
                return Ack(True, replace(s, visual_current=cmd.value or None, visual_next=cmd.next_asset or None))
            case Op.VISUAL_CUE:
                if not cmd.value:
                    return self._reject("asset required")
                return Ack(True, replace(s, visual_current=cmd.value, visual_next=None,
                                         visual_mode=VisualMode.MANUAL))
            case Op.VISUAL_PLAY:
                if s.visual_hold:
                    return self._reject("visuals held by the operator")
                if s.visual_mode is VisualMode.MANUAL:
                    return self._reject("manual visuals: automation may not change the picture")
                return Ack(True, replace(s, visual_current=cmd.value or None, visual_next=cmd.next_asset or None))
            case Op.VISUAL_BLOCK:
                if cmd.value and cmd.value not in (s.visual_current, s.visual_next):
                    return self._reject("asset not current or next")
                return Ack(True, replace(
                    s, visual_current=None if cmd.value in (None, s.visual_current) else s.visual_current,
                    visual_next=None if cmd.value in (None, s.visual_next) else s.visual_next))
            case Op.GRAPHIC_OFF:
                return Ack(True, replace(s, graphics=s.graphics - {cmd.value} if cmd.value else frozenset()))
        return self._reject(f"unknown op {cmd.op}")
