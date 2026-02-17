"""Command-line interface for voicecmd."""

from __future__ import annotations

import logging
import signal
import shutil
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

import click

from voicecmd import __version__
from voicecmd.audio import AudioCapture
from voicecmd.config import Config, get_default_config_path, load_config
from voicecmd.executor import CommandExecutor
from voicecmd.router import PhraseRouter
from voicecmd.stt_whispercpp import WhisperCppSTT
from voicecmd.wakeword import WakeWordDetector


def setup_logging(config: Config) -> logging.Logger:
    """Set up logging with file and console handlers.
    
    Args:
        config: Configuration object with logging settings
        
    Returns:
        Configured logger
    """
    logger = logging.getLogger("voicecmd")
    logger.setLevel(getattr(logging, config.logging.level))
    
    # Clear existing handlers
    logger.handlers = []
    
    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)
    
    # File handler with rotation
    try:
        log_path = Path(config.logging.file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        file_handler = RotatingFileHandler(
            log_path,
            maxBytes=config.logging.max_bytes,
            backupCount=config.logging.backup_count,
        )
        file_handler.setLevel(logging.DEBUG)
        file_formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
        )
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)
    except Exception as e:
        logger.warning(f"Failed to set up file logging: {e}")
    
    return logger


class VoiceCommandService:
    """Main service coordinating wake word, STT, and command execution."""
    
    def __init__(self, config: Config, logger: logging.Logger):
        """Initialize service.
        
        Args:
            config: Configuration object
            logger: Logger instance
        """
        self.config = config
        self.logger = logger
        self.running = False
        
        # Initialize components
        self.audio = AudioCapture(
            sample_rate=config.audio.sample_rate,
            channels=config.audio.channels,
            logger=logger,
        )
        
        self.stt = WhisperCppSTT(
            executable=config.stt.whisper_executable,
            model_name=config.stt.whisper_model,
            language=config.stt.language,
            threads=config.stt.threads,
            beam_size=config.stt.beam_size,
            best_of=config.stt.best_of,
            no_prints=config.stt.no_prints,
            logger=logger,
        )
        
        self.router = PhraseRouter(config.commands, config.router)
        self.executor = CommandExecutor(logger=logger)
        
        self.wake_detector: WakeWordDetector | None = None
        self._wake_event = threading.Event()
    
    def _on_wake_word(self) -> None:
        """Callback when wake word is detected."""
        self.logger.info("Wake word triggered")
        self._wake_event.set()
    
    def _process_command_window(self) -> None:
        """Process audio after wake word detection."""
        try:
            # Temporarily pause wake word detector to free microphone
            if self.wake_detector and self.wake_detector.is_running():
                self.logger.debug("Pausing wake word detector")
                self.wake_detector.stop()
            
            # Record audio
            self.logger.debug("Recording command audio")
            audio_path = self.audio.record_to_file(
                duration_seconds=self.config.audio.command_window_seconds,
                device=self.config.audio.input_device,
            )
            
            # Run STT
            self.logger.debug("Running speech-to-text")
            output_base = None
            artifacts_dir = None
            if self.config.debug.keep_last_audio:
                artifacts_dir = Path(self.config.debug.artifacts_dir).expanduser()
                artifacts_dir.mkdir(parents=True, exist_ok=True)
                output_base = artifacts_dir / "last"

            transcription = self.stt.transcribe(audio_path, output_base=output_base)

            if not transcription:
                # Clean up temp file unless debugging
                if self.config.debug.keep_last_audio and artifacts_dir is not None:
                    wav_dst = artifacts_dir / "last.wav"
                    shutil.copy2(audio_path, wav_dst)
                else:
                    audio_path.unlink(missing_ok=True)
                self.logger.warning("No text recognized")
                return

            text = transcription.text

            # Keep or clean up artifacts
            if self.config.debug.keep_last_audio:
                assert artifacts_dir is not None
                wav_dst = artifacts_dir / "last.wav"
                shutil.copy2(audio_path, wav_dst)
                (artifacts_dir / "last.txt").write_text(text + "\n")
                (artifacts_dir / "last.stderr.txt").write_text(transcription.stderr or "")
            else:
                audio_path.unlink(missing_ok=True)

            self.logger.info(f"Recognized: '{text}'")
            
            # Match phrase
            match = self.router.match_phrase(text)
            
            if not match:
                self.logger.info(f"Unrecognized command: '{text}'")
                return
            
            cmd_key = match.cmd_key
            cmd_config = match.cmd_config
            if match.is_fuzzy:
                self.logger.info(
                    f"Matched command (fuzzy={match.score:.3f}): {cmd_key} "
                    f"(phrase='{match.matched_phrase}')"
                )
            else:
                self.logger.info(f"Matched command: {cmd_key}")
            
            # Check cooldown
            if self.router.check_cooldown(cmd_key, cmd_config.cooldown_seconds):
                remaining = self.router.get_cooldown_remaining(
                    cmd_key, cmd_config.cooldown_seconds
                )
                self.logger.warning(
                    f"Command '{cmd_key}' in cooldown "
                    f"(remaining: {remaining:.1f}s)"
                )
                return
            
            # Execute command
            self.logger.info(f"Executing: {' '.join(cmd_config.command)}")
            result = self.executor.execute(cmd_config.command)
            
            if result.exit_code == 0:
                self.logger.info(f"Command succeeded (exit_code=0)")
            else:
                self.logger.error(
                    f"Command failed (exit_code={result.exit_code})"
                )
            
            # Record execution for cooldown
            self.router.record_execution(cmd_key)
            
        except Exception as e:
            self.logger.error(f"Error processing command window: {e}")
        
        finally:
            # Restart wake word detector
            if self.wake_detector and not self.wake_detector.is_running():
                self.logger.info("Restarting wake word detector")
                try:
                    self.wake_detector.start(self._on_wake_word)
                except Exception as e:
                    self.logger.error(f"Failed to restart wake word detector: {e}")
    
    def start(self) -> None:
        """Start the voice command service."""
        self.logger.info("Starting voice command service")
        self.running = True
        
        # Check if STT is available
        if not self.stt.check_available():
            self.logger.error(
                "whisper.cpp not available. "
                "Install from https://github.com/ggerganov/whisper.cpp"
            )
            return
        
        # Initialize wake word detector if enabled
        if self.config.wake_word.enabled:
            if not self.config.wake_word.porcupine_api_key:
                self.logger.error(
                    "Wake word enabled but porcupine_api_key not set in config. "
                    "Get key from https://console.picovoice.ai/"
                )
                return
            
            try:
                self.wake_detector = WakeWordDetector(
                    access_key=self.config.wake_word.porcupine_api_key,
                    keyword=self.config.wake_word.keyword,
                    sensitivity=self.config.wake_word.sensitivity,
                    device=self.config.wake_word.input_device,
                    logger=self.logger,
                )
                self.wake_detector.start(self._on_wake_word)
            except Exception as e:
                self.logger.error(f"Failed to start wake word detection: {e}")
                return
        else:
            self.logger.warning("Wake word disabled - service will not respond")
        
        # Main loop
        self.logger.info("Service running, listening for commands")
        
        try:
            while self.running:
                # Wait for wake word
                if self._wake_event.wait(timeout=1.0):
                    self._wake_event.clear()
                    self._process_command_window()
        
        except KeyboardInterrupt:
            self.logger.info("Interrupted by user")
        
        finally:
            self.stop()
    
    def stop(self) -> None:
        """Stop the voice command service."""
        self.logger.info("Stopping voice command service")
        self.running = False
        
        if self.wake_detector:
            self.wake_detector.stop()
        
        self.logger.info("Service stopped")


@click.group()
@click.version_option(version=__version__)
def main():
    """Offline voice command system for Linux."""
    pass


@main.command()
@click.option(
    "--config",
    type=click.Path(exists=True, dir_okay=False),
    help="Path to config.yaml",
)
def run(config: str | None):
    """Start voice command service."""
    # Load config
    config_path = Path(config) if config else get_default_config_path()
    
    try:
        cfg = load_config(config_path)
    except Exception as e:
        click.echo(f"Error loading config: {e}", err=True)
        sys.exit(1)
    
    # Set up logging
    logger = setup_logging(cfg)
    logger.info(f"Loaded config from: {config_path}")
    
    # Create service
    service = VoiceCommandService(cfg, logger)
    
    # Set up signal handlers
    def signal_handler(sig, frame):
        logger.info("Received signal, shutting down")
        service.stop()
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Start service
    service.start()


@main.command()
@click.option(
    "--config",
    type=click.Path(exists=True, dir_okay=False),
    help="Path to config.yaml",
)
@click.option(
    "--text",
    required=True,
    help="Text to test (simulates recognized speech)",
)
def test(config: str | None, text: str):
    """Test phrase matching without audio (dry-run)."""
    # Load config
    config_path = Path(config) if config else get_default_config_path()
    
    try:
        cfg = load_config(config_path)
    except Exception as e:
        click.echo(f"Error loading config: {e}", err=True)
        sys.exit(1)
    
    # Create router
    router = PhraseRouter(cfg.commands, cfg.router)
    
    # Normalize text
    normalized = router.normalize_text(text)
    click.echo(f"Input:      '{text}'")
    click.echo(f"Normalized: '{normalized}'")
    
    # Match phrase
    match = router.match_phrase(text)
    
    if match:
        click.echo(f"Match:      {match.cmd_key}")
        if match.is_fuzzy:
            click.echo(f"Phrase:     {match.matched_phrase} (fuzzy {match.score:.3f})")
        else:
            click.echo(f"Phrase:     {match.matched_phrase}")
        click.echo(f"Command:    {' '.join(match.cmd_config.command)}")
        click.echo(f"Cooldown:   {match.cmd_config.cooldown_seconds}s")
    else:
        click.echo("Match:      (none)")
        sys.exit(1)


@main.command(name="list")
@click.option(
    "--config",
    type=click.Path(exists=True, dir_okay=False),
    help="Path to config.yaml",
)
def list_commands(config: str | None):
    """List all configured commands and phrases."""
    # Load config
    config_path = Path(config) if config else get_default_config_path()
    
    try:
        cfg = load_config(config_path)
    except Exception as e:
        click.echo(f"Error loading config: {e}", err=True)
        sys.exit(1)
    
    click.echo(f"Configured commands ({len(cfg.commands)}):\n")
    
    for cmd_key, cmd_config in cfg.commands.items():
        click.echo(f"[{cmd_key}]")
        click.echo(f"  Command:  {' '.join(cmd_config.command)}")
        click.echo(f"  Phrases:  {', '.join(cmd_config.phrases)}")
        click.echo(f"  Cooldown: {cmd_config.cooldown_seconds}s")
        click.echo()


@main.command()
def devices():
    """List input devices and whether 16kHz capture works.

    Porcupine requires 16kHz mono int16 input. If your default ALSA device
    cannot do 16kHz directly, choose a resampling device (often named "pulse")
    and set `wake_word.input_device` / `audio.input_device` in your config.
    """
    import sounddevice as sd

    click.echo(f"Default device: {sd.default.device}\n")
    for i, d in enumerate(sd.query_devices()):
        if d.get("max_input_channels", 0) <= 0:
            continue
        ok16 = True
        try:
            sd.check_input_settings(
                device=i,
                samplerate=16000,
                channels=1,
                dtype="int16",
            )
        except Exception:
            ok16 = False
        click.echo(f"{i:3d} OK_16k={ok16} name={d['name']}")


if __name__ == "__main__":
    main()
