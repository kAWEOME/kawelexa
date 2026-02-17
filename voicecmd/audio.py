"""Audio capture using sounddevice."""

from __future__ import annotations

import logging
import tempfile
import wave
from pathlib import Path
from typing import Optional

import numpy as np
import sounddevice as sd


class AudioCapture:
    """Handles microphone audio capture."""
    
    def __init__(
        self,
        sample_rate: int = 16000,
        channels: int = 1,
        logger: Optional[logging.Logger] = None,
    ):
        """Initialize audio capture.
        
        Args:
            sample_rate: Sample rate in Hz
            channels: Number of audio channels (1=mono)
            logger: Logger instance, or None for default
        """
        self.sample_rate = sample_rate
        self.channels = channels
        self.logger = logger or logging.getLogger(__name__)
        
        # Verify audio device is available
        try:
            devices = sd.query_devices()
            self.logger.debug(f"Available audio devices: {devices}")
        except Exception as e:
            self.logger.error(f"Failed to query audio devices: {e}")
    
    def record_audio(
        self,
        duration_seconds: float,
        device: Optional[int | str] = None,
    ) -> np.ndarray:
        """Record audio from microphone.
        
        Args:
            duration_seconds: Duration to record in seconds
            device: Device index, or None for default
            
        Returns:
            NumPy array of audio samples (shape: [samples, channels])
            
        Raises:
            RuntimeError: If recording fails
        """
        try:
            self.logger.debug(
                f"Recording {duration_seconds}s audio at {self.sample_rate}Hz"
            )
            
            recording = sd.rec(
                int(duration_seconds * self.sample_rate),
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype=np.int16,
                device=device,
            )
            
            sd.wait()  # Wait until recording is finished
            
            self.logger.debug(f"Recording complete: shape={recording.shape}")
            return recording
            
        except Exception as e:
            raise RuntimeError(f"Audio recording failed: {e}") from e
    
    def save_wav(
        self,
        audio_data: np.ndarray,
        output_path: str | Path,
    ) -> None:
        """Save audio data to WAV file.
        
        Args:
            audio_data: NumPy array of audio samples
            output_path: Path to output WAV file
        """
        output_path = Path(output_path)
        
        with wave.open(str(output_path), "wb") as wf:
            wf.setnchannels(self.channels)
            wf.setsampwidth(2)  # 16-bit = 2 bytes
            wf.setframerate(self.sample_rate)
            wf.writeframes(audio_data.tobytes())
        
        self.logger.debug(f"Saved audio to {output_path}")
    
    def record_to_file(
        self,
        duration_seconds: float,
        output_path: Optional[str | Path] = None,
        device: Optional[int | str] = None,
    ) -> Path:
        """Record audio and save directly to WAV file.
        
        Args:
            duration_seconds: Duration to record in seconds
            output_path: Path to output file, or None for temp file
            device: Device index, or None for default
            
        Returns:
            Path to saved WAV file
        """
        # Record audio
        audio_data = self.record_audio(duration_seconds, device=device)
        
        # Create output path if not provided
        if output_path is None:
            fd, temp_path = tempfile.mkstemp(suffix=".wav", prefix="voicecmd_")
            import os
            os.close(fd)  # Close file descriptor
            output_path = Path(temp_path)
        else:
            output_path = Path(output_path)
        
        # Save to file
        self.save_wav(audio_data, output_path)
        
        return output_path
    
    def detect_silence(
        self,
        audio_data: np.ndarray,
        threshold_db: float = -40.0,
    ) -> tuple[int, int]:
        """Detect non-silent portion of audio.
        
        Args:
            audio_data: NumPy array of audio samples
            threshold_db: Silence threshold in dB
            
        Returns:
            Tuple of (start_index, end_index) for non-silent portion
        """
        # Convert to float and normalize
        audio_float = audio_data.astype(np.float32) / 32768.0
        
        # Compute RMS energy per frame (100ms frames)
        frame_length = int(0.1 * self.sample_rate)
        num_frames = len(audio_float) // frame_length
        
        energy_db = []
        for i in range(num_frames):
            frame = audio_float[i * frame_length:(i + 1) * frame_length]
            rms = np.sqrt(np.mean(frame ** 2))
            db = 20 * np.log10(rms + 1e-10)  # Avoid log(0)
            energy_db.append(db)
        
        # Find first and last frames above threshold
        start_frame = 0
        end_frame = num_frames - 1
        
        for i, db in enumerate(energy_db):
            if db > threshold_db:
                start_frame = i
                break
        
        for i in range(num_frames - 1, -1, -1):
            if energy_db[i] > threshold_db:
                end_frame = i
                break
        
        # Convert to sample indices
        start_index = start_frame * frame_length
        end_index = (end_frame + 1) * frame_length
        
        return start_index, end_index
    
    def trim_silence(
        self,
        audio_data: np.ndarray,
        threshold_db: float = -40.0,
    ) -> np.ndarray:
        """Trim silence from beginning and end of audio.
        
        Args:
            audio_data: NumPy array of audio samples
            threshold_db: Silence threshold in dB
            
        Returns:
            Trimmed audio array
        """
        start, end = self.detect_silence(audio_data, threshold_db)
        return audio_data[start:end]
