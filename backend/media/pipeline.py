"""11-stage checkpointed Media Studio reel pipeline with FFmpeg QA (Phase 14).

Stages (Part K Phase 14):
  topic -> script -> scenes -> visuals -> voiceover -> subtitles ->
  assembly -> licensed_audio -> render -> inspection -> export

Each stage saves its state to `checkpoint.json` under the job folder so a failed
render resumes cleanly WITHOUT regenerating the voiceover or earlier artifacts.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from backend.core.config import PROJECT_ROOT
from backend.core.errors import NovaOSError
from backend.media.tts import TTSAdapter, select_local_tts_adapter
from backend.media.types import (
    FORMAT_DIMENSIONS,
    PIPELINE_STAGES,
    InspectionReport,
    QACheck,
    ReelPipelineResult,
    ReelRequest,
    SceneSpec,
)
from backend.media.visuals import build_default_scenes, render_scene_frame

DEFAULT_MEDIA_ROOT = PROJECT_ROOT / "storage" / "artifacts" / "media"


class MediaPipelineError(NovaOSError):
    """Raised when a Media Studio stage fails."""


def _fmt_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def _write_srt(scenes: list[SceneSpec], out_path: Path) -> Path:
    cursor = 0.0
    blocks: list[str] = []
    for i, sc in enumerate(scenes, start=1):
        start = _fmt_srt_time(cursor)
        end = _fmt_srt_time(cursor + sc.duration_sec)
        blocks.append(f"{i}\n{start} --> {end}\n{sc.narration}\n")
        cursor += sc.duration_sec
    out_path.write_text("\n".join(blocks), encoding="utf-8")
    return out_path


def _load_checkpoint(ckpt_path: Path) -> dict[str, Any]:
    if not ckpt_path.is_file():
        return {"stages": {}}
    data = json.loads(ckpt_path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {"stages": {}}


def _save_checkpoint(ckpt_path: Path, state: dict[str, Any]) -> None:
    ckpt_path.parent.mkdir(parents=True, exist_ok=True)
    ckpt_path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _stage_artifacts_exist(entry: dict[str, Any]) -> bool:
    if entry.get("status") != "DONE":
        return False
    for p in entry.get("artifacts", []):
        if not Path(str(p)).is_file():
            return False
    return True


def _run_cmd(cmd: list[str], *, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(  # noqa: S603 - fixed local ffmpeg/ffprobe args, shell=False
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        raise MediaPipelineError(f"Command failed ({cmd[0]}): {proc.stderr[-500:]}")
    return proc


def _probe_media(ffprobe: str, mp4_path: Path) -> dict[str, Any]:
    proc = _run_cmd(
        [
            ffprobe,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(mp4_path),
        ],
        timeout=30,
    )
    data: dict[str, Any] = json.loads(proc.stdout)
    return data


def _measure_loudness_and_silence(
    ffmpeg: str,
    mp4_path: Path,
) -> tuple[float | None, float]:
    ebur = subprocess.run(  # noqa: S603 - fixed local ffmpeg, shell=False
        [
            ffmpeg,
            "-i",
            str(mp4_path),
            "-af",
            "ebur128=framelog=verbose,silencedetect=noise=-45dB:d=3.0",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    text = ebur.stderr
    lufs_match = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", text)
    integrated_lufs = float(lufs_match[-1]) if lufs_match else None
    sil_matches = [float(m) for m in re.findall(r"silence_duration:\s*(\d+(?:\.\d+)?)", text)]
    max_silence = max(sil_matches) if sil_matches else 0.0
    return integrated_lufs, max_silence


def inspect_reel(
    *,
    mp4_path: Path,
    srt_path: Path,
    req: ReelRequest,
    scenes: list[SceneSpec],
) -> InspectionReport:
    """Run all 8 Phase 14 automated QA checks using real ffprobe & ffmpeg analysis."""
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise MediaPipelineError("ffmpeg and ffprobe are required for reel inspection.")

    probe = _probe_media(ffprobe, mp4_path)
    streams = probe.get("streams", [])
    v_stream: dict[str, Any] = next(
        (s for s in streams if s.get("codec_type") == "video"), {}
    )
    a_stream: dict[str, Any] = next(
        (s for s in streams if s.get("codec_type") == "audio"), {}
    )
    fmt_info = probe.get("format", {})

    duration = float(fmt_info.get("duration") or v_stream.get("duration") or 0.0)
    v_dur = float(v_stream.get("duration") or duration)
    a_dur = float(a_stream.get("duration") or duration)
    sync_delta = abs(v_dur - a_dur)
    width = int(v_stream.get("width") or 0)
    height = int(v_stream.get("height") or 0)
    ratio = (width / height) if height else 0.0

    expected_w, expected_h = FORMAT_DIMENSIONS[req.format]
    expected_ratio = expected_w / expected_h
    lufs, max_silence = _measure_loudness_and_silence(ffmpeg, mp4_path)

    srt_text = srt_path.read_text(encoding="utf-8") if srt_path.is_file() else ""
    srt_ok = all(sc.narration in srt_text for sc in scenes) and "-->" in srt_text
    cta_ok = bool(req.cta.strip()) and req.cta in srt_text and any(sc.is_cta for sc in scenes)

    checks = [
        QACheck(
            name="duration",
            passed=abs(duration - req.target_duration_sec) <= 1.0,
            value=f"{duration:.2f}s",
            threshold=f"{req.target_duration_sec:.1f}s ± 1.0s",
        ),
        QACheck(
            name="resolution",
            passed=(width == expected_w and height == expected_h),
            value=f"{width}x{height}",
            threshold=f"{expected_w}x{expected_h}",
        ),
        QACheck(
            name="aspect_ratio",
            passed=abs(ratio - expected_ratio) <= 0.01,
            value=f"{ratio:.4f}",
            threshold=f"{expected_ratio:.4f} ± 0.01",
        ),
        QACheck(
            name="loudness",
            passed=(lufs is not None and -24.0 <= lufs <= -10.0),
            value=f"{lufs:.1f} LUFS" if lufs is not None else "unknown",
            threshold="-24.0 to -10.0 LUFS",
        ),
        QACheck(
            name="silence",
            passed=max_silence < 3.0,
            value=f"{max_silence:.2f}s",
            threshold="< 3.0s continuous silence",
        ),
        QACheck(
            name="audio_sync",
            passed=sync_delta <= 0.5,
            value=f"{sync_delta:.3f}s",
            threshold="<= 0.5s delta",
        ),
        QACheck(
            name="subtitle_match",
            passed=srt_ok,
            value=f"{len(scenes)} cues" if srt_ok else "mismatch",
            threshold="All scene lines present in SRT",
        ),
        QACheck(
            name="cta",
            passed=cta_ok,
            value="present" if cta_ok else "missing",
            threshold="CTA in scene list and SRT",
        ),
    ]
    return InspectionReport(
        passed=all(c.passed for c in checks),
        duration_sec=round(duration, 3),
        width=width,
        height=height,
        aspect_ratio=round(ratio, 4),
        integrated_lufs=lufs,
        max_silence_sec=round(max_silence, 3),
        audio_sync_delta_sec=round(sync_delta, 4),
        checks=checks,
    )


def run_reel_pipeline(
    req: ReelRequest,
    *,
    output_root: Path | None = None,
    tts_adapter: TTSAdapter | None = None,
    simulate_render_failure: bool = False,
) -> ReelPipelineResult:
    """Execute (or resume) the 11-stage checkpointed Media Studio reel pipeline."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise MediaPipelineError("ffmpeg is required but not installed on PATH.")

    job_dir = (output_root or DEFAULT_MEDIA_ROOT) / req.job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = job_dir / "checkpoint.json"
    state = _load_checkpoint(ckpt_path)
    stages: dict[str, Any] = state.setdefault("stages", {})

    executed: list[str] = []
    resumed: list[str] = []

    def _done(name: str) -> bool:
        entry = stages.get(name)
        if isinstance(entry, dict) and _stage_artifacts_exist(entry):
            resumed.append(name)
            return True
        return False

    def _mark(name: str, data: dict[str, Any], artifacts: list[Path] | None = None) -> None:
        stages[name] = {
            "status": "DONE",
            "data": data,
            "artifacts": [str(p) for p in (artifacts or [])],
        }
        executed.append(name)
        _save_checkpoint(ckpt_path, state)

    # 1. topic
    if not _done("topic"):
        _mark("topic", {"topic": req.topic, "brand": req.brand, "format": req.format})

    # 2. script
    if not _done("script"):
        scenes_preview = build_default_scenes(req)
        script_text = "\n".join(f"[{s.label}] {s.narration}" for s in scenes_preview)
        script_path = job_dir / "script.txt"
        script_path.write_text(script_text, encoding="utf-8")
        _mark("script", {"script": script_text, "cta": req.cta}, [script_path])

    # 3. scenes
    if not _done("scenes"):
        scenes = build_default_scenes(req)
        scenes_path = job_dir / "scenes.json"
        scenes_path.write_text(
            json.dumps([s.model_dump() for s in scenes], indent=2), encoding="utf-8"
        )
        _mark("scenes", {"scenes": [s.model_dump() for s in scenes]}, [scenes_path])
    scenes = [SceneSpec.model_validate(s) for s in stages["scenes"]["data"]["scenes"]]

    # 4. visuals
    if not _done("visuals"):
        frame_paths: list[Path] = []
        for sc in scenes:
            out_png = job_dir / f"scene_{sc.index:02d}.png"
            render_scene_frame(req, sc, total_scenes=len(scenes), output_png=out_png)
            frame_paths.append(out_png)
        _mark("visuals", {"frames": [str(p) for p in frame_paths]}, frame_paths)
    frame_paths = [Path(p) for p in stages["visuals"]["data"]["frames"]]

    # 5. voiceover (checkpointed so failed render NEVER regenerates voice!)
    if not _done("voiceover"):
        adapter = tts_adapter or select_local_tts_adapter()
        vo_raw = job_dir / "voiceover_raw.wav"
        narration_all = " ... ".join(sc.narration for sc in scenes)
        adapter.synthesize(narration_all, vo_raw)
        _mark("voiceover", {"adapter": adapter.name, "path": str(vo_raw)}, [vo_raw])
    vo_raw = Path(stages["voiceover"]["data"]["path"])
    tts_name = str(stages["voiceover"]["data"]["adapter"])

    # 6. subtitles
    srt_path = job_dir / "subtitles.srt"
    if not _done("subtitles"):
        _write_srt(scenes, srt_path)
        _mark("subtitles", {"path": str(srt_path), "cues": len(scenes)}, [srt_path])

    # 7. assembly (FFmpeg concat manifest matching exact scene durations)
    concat_path = job_dir / "concat.txt"
    if not _done("assembly"):
        lines: list[str] = []
        for sc, img_p in zip(scenes, frame_paths, strict=True):
            safe_p = img_p.resolve().as_posix().replace("'", "'\\''")
            lines.append(f"file '{safe_p}'")
            lines.append(f"duration {sc.duration_sec:.3f}")
        last_p = frame_paths[-1].resolve().as_posix().replace("'", "'\\''")
        lines.append(f"file '{last_p}'")
        concat_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        _mark("assembly", {"concat": str(concat_path)}, [concat_path])

    # 8. licensed_audio (royalty-free procedural ambient bed via FFmpeg)
    bed_wav = job_dir / "ambient_bed.wav"
    if not _done("licensed_audio"):
        dur_str = f"{req.target_duration_sec:.3f}"
        _run_cmd(
            [
                ffmpeg,
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=220:duration={dur_str}",
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=277.18:duration={dur_str}",
                "-filter_complex",
                "[0:a][1:a]amix=inputs=2:duration=longest,volume=0.12,"
                "afade=t=in:d=1.5,afade=t=out:st="
                f"{max(0.0, req.target_duration_sec - 2.0):.2f}:d=2.0",
                "-ar",
                "48000",
                "-ac",
                "2",
                str(bed_wav),
            ],
            timeout=60,
        )
        _mark(
            "licensed_audio",
            {"path": str(bed_wav), "license": "procedural_cc0_generated"},
            [bed_wav],
        )

    # 9. render
    mp4_path = job_dir / "reel.mp4"
    if not _done("render"):
        if simulate_render_failure:
            stages["render"] = {"status": "FAILED", "error": "Simulated render failure"}
            _save_checkpoint(ckpt_path, state)
            raise MediaPipelineError("Simulated render failure (earlier stages checkpointed).")

        width, height = FORMAT_DIMENSIONS[req.format]
        dur_str = f"{req.target_duration_sec:.3f}"
        # Pad voiceover with gentle silence tail if shorter than target, mix over ambient bed,
        # and normalize integrated loudness to -16 LUFS so loudness & silence QA pass reliably.
        filter_complex = (
            f"[1:a]aresample=48000,aformat=channel_layouts=stereo,"
            f"apad=whole_dur={dur_str},atrim=0:{dur_str}[vo];"
            f"[2:a]atrim=0:{dur_str}[bed];"
            f"[vo][bed]amix=inputs=2:duration=first:weights=1.0 0.7,"
            f"loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
        )
        _run_cmd(
            [
                ffmpeg,
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_path),
                "-i",
                str(vo_raw),
                "-i",
                str(bed_wav),
                "-filter_complex",
                filter_complex,
                "-map",
                "0:v:0",
                "-map",
                "[aout]",
                "-vf",
                f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,format=yuv420p",
                "-r",
                "24",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-tune",
                "stillimage",
                "-g",
                "48",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-t",
                dur_str,
                "-movflags",
                "+faststart",
                str(mp4_path),
            ],
            timeout=120,
        )
        _mark("render", {"mp4": str(mp4_path)}, [mp4_path])

    # 10. inspection
    inspection_path = job_dir / "inspection.json"
    if not _done("inspection"):
        report = inspect_reel(mp4_path=mp4_path, srt_path=srt_path, req=req, scenes=scenes)
        inspection_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        _mark("inspection", report.model_dump(), [inspection_path])
    report = InspectionReport.model_validate(stages["inspection"]["data"])

    # 11. export
    meta_path = job_dir / "manifest.json"
    if not _done("export"):
        manifest = {
            "job_id": req.job_id,
            "topic": req.topic,
            "brand": req.brand,
            "format": req.format,
            "output_mp4": str(mp4_path),
            "subtitles_srt": str(srt_path),
            "inspection_json": str(inspection_path),
            "tts_adapter": tts_name,
            "audio_license": "procedural_cc0_generated",
            "stages": list(PIPELINE_STAGES),
            "qa_passed": report.passed,
        }
        meta_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        _mark("export", manifest, [meta_path])

    return ReelPipelineResult(
        job_id=req.job_id,
        format=req.format,
        output_mp4=str(mp4_path),
        subtitles_srt=str(srt_path),
        inspection_json=str(inspection_path),
        tts_adapter=tts_name,
        audio_license="procedural_cc0_generated",
        executed_stages=executed,
        resumed_stages=resumed,
        inspection=report,
        metadata=dict(stages["export"]["data"]),
    )
