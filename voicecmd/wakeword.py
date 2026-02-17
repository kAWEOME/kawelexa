"""Wake word detection using Porcupine."""

from __future__ import annotations

import logging
import struct
import threading
from typing import Callable, Optional

import pvporcupine
import sounddevice as sd


class WakeWordDetector:
    """Wake word detection using Porcupine."""
    
    def __init__(
        self,
        access_key: str,
        keyword: str = "computer",
        sensitivity: float = 0.5,
        device: int | str | None = None,
        logger: Optional[logging.Logger] = None,
    ):
        """Initialize wake word detector.
        
        Args:
            access_key: Porcupine API access key
            keyword: Built-in keyword name (e.g., "computer")
            sensitivity: Detection sensitivity (0.0 to 1.0)
            logger: Logger instance, or None for default
            
        Raises:
            ValueError: If access_key is empty or invalid
        """
        if not access_key:
            raise ValueError("Porcupine access_key is required")
        
        self.access_key = access_key
        self.keyword = keyword
        self.sensitivity = sensitivity
        self.device = device
        self.logger = logger or logging.getLogger(__name__)
        
        self.porcupine: Optional[pvporcupine.Porcupine] = None
        self.audio_stream: Optional[sd.InputStream] = None
        self._running = False
        self._detection_thread: Optional[threading.Thread] = None
        self._callback: Optional[Callable[[], None]] = None
    
    def start(self, callback: Callable[[], None]) -> None:
        """Start wake word detection in background thread.
        
        Args:
            callback: Function to call when wake word detected
            
        Raises:
            RuntimeError: If already running or initialization fails
        """
        if self._running:
            raise RuntimeError("Wake word detector already running")
        
        self._callback = callback
        
        try:
            # Initialize Porcupine
            self.logger.info(f"Initializing Porcupine with keyword: {self.keyword}")
            self.porcupine = pvporcupine.create(
                access_key=self.access_key,
                keywords=[self.keyword],
                sensitivities=[self.sensitivity],
            )
            
            self.logger.info(
                f"Porcupine initialized: sample_rate={self.porcupine.sample_rate}Hz, "
                f"frame_length={self.porcupine.frame_length}"
            )
            
            # Start detection thread
            self._running = True
            self._detection_thread = threading.Thread(
                target=self._detection_loop,
                daemon=True,
            )
            self._detection_thread.start()
            
            self.logger.info("Wake word detection started")
            
        except Exception as e:
            self.logger.error(f"Failed to start wake word detection: {e}")
            self.stop()
            raise RuntimeError(f"Wake word detector initialization failed: {e}") from e
    
    def stop(self) -> None:
        """Stop wake word detection."""
        if not self._running:
            return
        
        self.logger.info("Stopping wake word detection")
        self._running = False
        
        if self._detection_thread:
            self._detection_thread.join(timeout=2.0)
            self._detection_thread = None
        
        if self.audio_stream:
            self.audio_stream.close()
            self.audio_stream = None
        
        if self.porcupine:
            self.porcupine.delete()
            self.porcupine = None
        
        self.logger.info("Wake word detection stopped")
    
    def _detection_loop(self) -> None:
        """Main detection loop (runs in background thread)."""
        if not self.porcupine:
            self.logger.error("Porcupine not initialized")
            return
        
        try:
            # Open audio stream
            self.audio_stream = sd.InputStream(
                channels=1,
                samplerate=self.porcupine.sample_rate,
                dtype="int16",
                blocksize=self.porcupine.frame_length,
                device=self.device,
            )
            self.audio_stream.start()
            
            self.logger.debug("Audio stream started, listening for wake word")
            
            while self._running:
                # Read audio frame
                audio_frame, overflowed = self.audio_stream.read(
                    self.porcupine.frame_length
                )
                
                if overflowed:
                    self.logger.warning("Audio buffer overflow detected")
                
                # Convert to 1D array of int16
                pcm = audio_frame.flatten()
                
                # Process with Porcupine
                keyword_index = self.porcupine.process(pcm)
                
                if keyword_index >= 0:
                    self.logger.info(f"Wake word detected: {self.keyword}")
                    
                    # Call callback
                    if self._callback:
                        try:
                            self._callback()
                        except Exception as e:
                            self.logger.error(f"Wake word callback failed: {e}")
        
        except Exception as e:
            self.logger.error(f"Detection loop error: {e}")
        
        finally:
            if self.audio_stream:
                self.audio_stream.stop()
    
    def is_running(self) -> bool:
        """Check if detector is running.
        
        Returns:
            True if detector is running
        """
        return self._running
    
    @staticmethod
    def check_available(access_key: str) -> bool:
        """Check if Porcupine is available with given access key.
        
        Args:
            access_key: Porcupine API access key
            
        Returns:
            True if Porcupine can be initialized
        """
        if not access_key:
            return False
        
        try:
            porcupine = pvporcupine.create(
                access_key=access_key,
                keywords=["computer"],
            )
            porcupine.delete()
            return True
        except Exception:
            return False
