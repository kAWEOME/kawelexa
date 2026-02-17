"""Configuration loading and validation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass
class WakeWordConfig:
    """Wake word detection settings."""
    enabled: bool = True
    keyword: str = "computer"
    porcupine_api_key: str = ""
    sensitivity: float = 0.5
    # Optional input device override for PortAudio/sounddevice.
    # Can be an integer index (from `voicecmd devices`) or a string device name
    # like "pulse". If None, PortAudio chooses its default input device.
    input_device: int | str | None = None


@dataclass
class AudioConfig:
    """Audio capture settings."""
    sample_rate: int = 16000
    channels: int = 1
    command_window_seconds: float = 2.5
    silence_threshold_db: float = -40.0
    # Optional input device override for recording command audio.
    input_device: int | str | None = None


@dataclass
class STTConfig:
    """Speech-to-text settings."""
    backend: str = "whispercpp"
    whisper_model: str = "base"
    whisper_executable: str = "whisper-cpp"
    language: str = "en"
    threads: int | None = None
    beam_size: int | None = None
    best_of: int | None = None
    no_prints: bool = True


@dataclass
class CommandConfig:
    """Single command configuration."""
    phrases: list[str]
    command: list[str]
    requires_confirmation: bool = False
    cooldown_seconds: float = 1.0


@dataclass
class LoggingConfig:
    """Logging configuration."""
    file: str = "/tmp/voicecmd.log"
    max_bytes: int = 10485760  # 10MB
    backup_count: int = 3
    level: str = "INFO"


@dataclass
class RouterConfig:
    """Routing/matching settings."""
    enable_fuzzy: bool = True
    fuzzy_threshold: float = 0.90


@dataclass
class DebugConfig:
    """Debug/diagnostic settings."""
    keep_last_audio: bool = False
    artifacts_dir: str = "~/.cache/voicecmd/artifacts"


@dataclass
class Config:
    """Main configuration container."""
    wake_word: WakeWordConfig
    audio: AudioConfig
    stt: STTConfig
    router: RouterConfig
    debug: DebugConfig
    commands: dict[str, CommandConfig]
    logging: LoggingConfig


def load_config(path: str | Path) -> Config:
    """Load and validate configuration from YAML file.
    
    Args:
        path: Path to config.yaml
        
    Returns:
        Validated Config object
        
    Raises:
        FileNotFoundError: If config file doesn't exist
        ValueError: If config is invalid
    """
    path = Path(path).expanduser()
    
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    
    with open(path, "r") as f:
        data = yaml.safe_load(f)
    
    if not isinstance(data, dict):
        raise ValueError("Config must be a YAML dictionary")
    
    # Parse wake_word section
    wake_word_data = data.get("wake_word", {})
    wake_word = WakeWordConfig(
        enabled=wake_word_data.get("enabled", True),
        keyword=wake_word_data.get("keyword", "computer"),
        porcupine_api_key=wake_word_data.get("porcupine_api_key", ""),
        sensitivity=float(wake_word_data.get("sensitivity", 0.5)),
        input_device=wake_word_data.get("input_device", None),
    )
    
    # Parse audio section
    audio_data = data.get("audio", {})
    audio = AudioConfig(
        sample_rate=int(audio_data.get("sample_rate", 16000)),
        channels=int(audio_data.get("channels", 1)),
        command_window_seconds=float(audio_data.get("command_window_seconds", 2.5)),
        silence_threshold_db=float(audio_data.get("silence_threshold_db", -40.0)),
        input_device=audio_data.get("input_device", None),
    )
    
    # Parse stt section
    stt_data = data.get("stt", {})
    stt = STTConfig(
        backend=stt_data.get("backend", "whispercpp"),
        whisper_model=stt_data.get("whisper_model", "base"),
        whisper_executable=stt_data.get("whisper_executable", "whisper-cpp"),
        language=stt_data.get("language", "en"),
        threads=(int(stt_data["threads"]) if "threads" in stt_data and stt_data["threads"] is not None else None),
        beam_size=(int(stt_data["beam_size"]) if "beam_size" in stt_data and stt_data["beam_size"] is not None else None),
        best_of=(int(stt_data["best_of"]) if "best_of" in stt_data and stt_data["best_of"] is not None else None),
        no_prints=bool(stt_data.get("no_prints", True)),
    )

    # Parse router section
    router_data = data.get("router", {})
    router = RouterConfig(
        enable_fuzzy=bool(router_data.get("enable_fuzzy", True)),
        fuzzy_threshold=float(router_data.get("fuzzy_threshold", 0.90)),
    )

    # Parse debug section
    debug_data = data.get("debug", {})
    debug = DebugConfig(
        keep_last_audio=bool(debug_data.get("keep_last_audio", False)),
        artifacts_dir=str(debug_data.get("artifacts_dir", "~/.cache/voicecmd/artifacts")),
    )
    
    # Parse commands section
    commands_data = data.get("commands", {})
    if not commands_data:
        raise ValueError("Config must have at least one command")
    
    commands = {}
    for cmd_key, cmd_data in commands_data.items():
        if not isinstance(cmd_data, dict):
            raise ValueError(f"Command '{cmd_key}' must be a dictionary")
        
        phrases = cmd_data.get("phrases", [])
        if not phrases:
            raise ValueError(f"Command '{cmd_key}' must have at least one phrase")
        
        command = cmd_data.get("command", [])
        if not command:
            raise ValueError(f"Command '{cmd_key}' must have a command array")
        
        commands[cmd_key] = CommandConfig(
            phrases=phrases,
            command=command,
            requires_confirmation=cmd_data.get("requires_confirmation", False),
            cooldown_seconds=float(cmd_data.get("cooldown_seconds", 1.0)),
        )
    
    # Parse logging section
    logging_data = data.get("logging", {})
    logging = LoggingConfig(
        file=logging_data.get("file", "/tmp/voicecmd.log"),
        max_bytes=int(logging_data.get("max_bytes", 10485760)),
        backup_count=int(logging_data.get("backup_count", 3)),
        level=logging_data.get("level", "INFO"),
    )
    
    return Config(
        wake_word=wake_word,
        audio=audio,
        stt=stt,
        router=router,
        debug=debug,
        commands=commands,
        logging=logging,
    )


def get_default_config_path() -> Path:
    """Get default config path (in same dir as this module)."""
    return Path(__file__).parent.parent / "config.yaml"
