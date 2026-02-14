# VoiceCmd - Quick Reference

## Installation
```bash
cd /path/to/kawelexa
bash setup.sh
```

## Configuration
Create your local config (kept out of git):

```bash
cp config.example.yaml config.yaml
```

Then edit `config.yaml`:
- Add Porcupine API key from https://console.picovoice.ai/
- Update commands to match your system
- Adjust wake word sensitivity if needed

## Testing
```bash
# Test phrase matching (dry-run, no audio)
voicecmd test --text "switch to tv"

# List all configured commands
voicecmd list

# Run tests
python -m pytest tests/
```

## Running
```bash
# Foreground (for testing)
voicecmd run

# Background systemd service
systemctl --user start voicecmd
systemctl --user enable voicecmd  # Auto-start on login

# Check status
systemctl --user status voicecmd
journalctl --user -u voicecmd -f
```

## Default Commands

| Phrase | Action |
|--------|--------|
| "switch to tv" | Switch display to TV |
| "switch to pc" | Switch display to PC/monitor |
| "turn desk light on" | Turn desk light on |
| "turn desk light off" | Turn desk light off |
| "desk light change color" | Cycle desk light color |

## File Structure
```
kawelexa/
├── voicecmd/           # Main package
│   ├── audio.py        # Microphone capture
│   ├── wakeword.py     # Porcupine wake word
│   ├── stt_whispercpp.py  # Speech-to-text
│   ├── router.py       # Phrase matching
│   ├── executor.py     # Command execution
│   ├── config.py       # Config loading
│   └── cli.py          # CLI interface
├── config.yaml         # Configuration
├── README.md           # Full documentation
├── setup.sh            # Setup helper
└── systemd/            # Service files
    └── voicecmd.service
```

## Troubleshooting Quick Checks

1. **Wake word not working?**
   - Check API key is set in config.yaml
   - Test mic: `python -c "import sounddevice as sd; print(sd.query_devices())"`
   - Increase sensitivity in config

2. **Commands not executing?**
   - Test phrase: `voicecmd test --text "your phrase"`
   - Check command path: `which switch-display`
   - Check logs: `tail -f /tmp/voicecmd.log`

3. **High CPU usage?**
   - Use smaller whisper model: `whisper_model: "tiny"`
   - Check service is running with Nice=10
   - Reduce wake word sensitivity

## Performance
- Idle: ~2-5% CPU (wake word only)
- Active: ~20-40% CPU for 2-3s (STT)
- Memory: ~200MB
- Latency: 2-4 seconds wake→execute

## Adding Commands
```yaml
commands:
  my_new_command:
    phrases: ["my phrase", "alternate phrase"]
    command: ["/path/to/binary", "arg1"]
    cooldown_seconds: 1
```

Then restart: `systemctl --user restart voicecmd`
