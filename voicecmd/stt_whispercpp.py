"""Speech-to-text using whisper.cpp."""

from __future__ import annotations

import logging
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class Transcription:
    text: str
    output_txt_path: Path | None
    stderr: str


class WhisperCppSTT:
    """Speech-to-text using whisper.cpp binary."""
    
    def __init__(
        self,
        executable: str = "whisper-cpp",
        model_path: Optional[str] = None,
        model_name: str = "base",
        language: str = "en",
        threads: int | None = None,
        beam_size: int | None = None,
        best_of: int | None = None,
        no_prints: bool = True,
        logger: Optional[logging.Logger] = None,
    ):
        """Initialize whisper.cpp STT.
        
        Args:
            executable: Path to whisper.cpp executable (or command name if in PATH)
            model_path: Path to model file (.bin), or None to use default location
            model_name: Model name (e.g., "base", "small") if model_path not provided
            logger: Logger instance, or None for default
        """
        self.executable = executable
        self.model_name = model_name
        self.language = language
        self.threads = threads
        self.beam_size = beam_size
        self.best_of = best_of
        self.no_prints = no_prints
        self.logger = logger or logging.getLogger(__name__)
        
        # Determine model path
        if model_path:
            self.model_path = Path(model_path)
        else:
            # Try common locations
            self.model_path = self._find_model(model_name)
        
        if self.model_path and not self.model_path.exists():
            self.logger.warning(f"Model not found: {self.model_path}")
            self.model_path = None
    
    def _find_model(self, model_name: str) -> Optional[Path]:
        """Try to locate whisper model file.
        
        Args:
            model_name: Model name (e.g., "base")
            
        Returns:
            Path to model file, or None if not found
        """
        # Common locations for whisper.cpp models
        possible_paths = [
            Path(f"./models/ggml-{model_name}.bin"),
            Path(f"~/whisper.cpp/models/ggml-{model_name}.bin").expanduser(),
            Path(f"/usr/local/share/whisper/models/ggml-{model_name}.bin"),
            Path(f"~/.local/share/whisper/models/ggml-{model_name}.bin").expanduser(),
        ]
        
        for path in possible_paths:
            if path.exists():
                self.logger.debug(f"Found model at: {path}")
                return path
        
        self.logger.debug(f"Model '{model_name}' not found in common locations")
        return None
    
    def transcribe(
        self,
        audio_path: str | Path,
        timeout: float = 30.0,
        output_base: Path | None = None,
    ) -> Optional[Transcription]:
        """Transcribe audio file to text.
        
        Args:
            audio_path: Path to WAV audio file
            timeout: Timeout in seconds
            output_base: If set, whisper-cli will write outputs to
                `<output_base>.<ext>` (e.g. `<output_base>.txt`) and the returned
                Transcription will include the output path. If not set, a temp
                dir is used and the output file is not persisted.
            
        Returns:
            Transcription, or None if transcription failed
        """
        audio_path = Path(audio_path)
        
        if not audio_path.exists():
            self.logger.error(f"Audio file not found: {audio_path}")
            return None
        
        if not self.model_path:
            self.logger.error(
                f"Whisper model not configured. "
                f"Please specify model_path or place model in common location."
            )
            return None
        
        temp_dir: tempfile.TemporaryDirectory[str] | None = None
        try:
            if output_base is None:
                temp_dir = tempfile.TemporaryDirectory(prefix="whisper_")
                out_base = Path(temp_dir.name) / "out"
            else:
                out_base = output_base
                out_base.parent.mkdir(parents=True, exist_ok=True)

            cmd = [
                self.executable,
                "-m", str(self.model_path),
                "-f", str(audio_path),
                "-l", self.language,
                "-otxt",  # Output text format
                "-of", str(out_base),
            ]

            if self.threads is not None:
                cmd += ["--threads", str(self.threads)]
            if self.beam_size is not None:
                cmd += ["--beam-size", str(self.beam_size)]
            if self.best_of is not None:
                cmd += ["--best-of", str(self.best_of)]
            if self.no_prints:
                cmd += ["--no-prints"]
            
            self.logger.debug(f"Running whisper.cpp: {' '.join(cmd)}")

            result = subprocess.run(
                cmd,
                cwd=(Path(temp_dir.name) if temp_dir is not None else None),
                capture_output=True,
                timeout=timeout,
                text=True,
                check=False,
            )

            if result.returncode != 0:
                self.logger.error(
                    f"whisper.cpp failed: exit_code={result.returncode}"
                )
                if result.stderr:
                    self.logger.error(f"stderr: {result.stderr}")
                return None

            output_path = Path(str(out_base) + ".txt")

            if not output_path.exists():
                self.logger.error(f"Output file not created: {output_path}")
                return None

            text = output_path.read_text().strip()
            self.logger.debug(f"Transcribed: '{text}'")

            return Transcription(
                text=text,
                output_txt_path=(output_path if output_base is not None else None),
                stderr=result.stderr or "",
            )

        except subprocess.TimeoutExpired:
            self.logger.error(f"whisper.cpp timed out after {timeout}s")
            return None

        except FileNotFoundError:
            self.logger.error(
                f"whisper.cpp executable not found: {self.executable}. "
                f"Install from https://github.com/ggerganov/whisper.cpp"
            )
            return None

        except Exception as e:
            self.logger.error(f"Transcription failed: {e}")
            return None

        finally:
            if temp_dir is not None:
                temp_dir.cleanup()
    
    def check_available(self) -> bool:
        """Check if whisper.cpp is available.
        
        Returns:
            True if executable and model are available
        """
        try:
            result = subprocess.run(
                [self.executable, "--help"],
                capture_output=True,
                timeout=5.0,
                check=False,
            )
            has_executable = result.returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired):
            has_executable = False
        
        has_model = self.model_path is not None and self.model_path.exists()
        
        return has_executable and has_model
