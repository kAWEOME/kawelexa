"""Phrase routing with normalization and cooldown tracking."""

from __future__ import annotations

import difflib
import re
import time
from dataclasses import dataclass
from typing import Optional

from voicecmd.config import CommandConfig, RouterConfig


@dataclass(frozen=True)
class PhraseMatch:
    cmd_key: str
    cmd_config: CommandConfig
    matched_phrase: str
    score: float
    is_fuzzy: bool


class PhraseRouter:
    """Routes normalized text to configured commands with cooldown tracking."""
    
    def __init__(self, commands: dict[str, CommandConfig], router_config: RouterConfig | None = None):
        """Initialize router with command configurations.
        
        Args:
            commands: Dictionary mapping command keys to CommandConfig objects
            router_config: Matching settings
        """
        self.commands = commands
        self.router_config = router_config or RouterConfig()
        self._last_execution: dict[str, float] = {}
    
    @staticmethod
    def normalize_text(text: str) -> str:
        """Normalize text for phrase matching.
        
        Rules:
        - Lowercase
        - Strip leading/trailing whitespace
        - Remove punctuation (.,!?)
        - Collapse multiple spaces to single space
        
        Args:
            text: Raw text to normalize
            
        Returns:
            Normalized text
        """
        # Lowercase
        text = text.lower()
        
        # Remove punctuation (keep apostrophes out too)
        text = re.sub(r"[.,!?\"]", "", text)
        
        # Strip and collapse whitespace
        text = text.strip()
        text = re.sub(r'\s+', ' ', text)

        # Targeted rewrites for common command-and-control tokens
        #
        # - "t v" / "tee vee" -> "tv"
        # - "p c" -> "pc"
        text = re.sub(r"\btee\s*vee\b", "tv", text)
        text = re.sub(r"\bt\s+v\b", "tv", text)
        text = re.sub(r"\bp\s+c\b", "pc", text)

        # Common homophone slip for "switch to X"
        text = re.sub(r"\bswitch\s+two\s+(tv|pc)\b", r"switch to \1", text)
        
        return text
    
    def match_phrase(self, text: str) -> Optional[PhraseMatch]:
        """Match text to a configured command (exact first, then fuzzy).
        
        Args:
            text: Text to match (will be normalized)
            
        Returns:
            PhraseMatch if matched, None otherwise
        """
        normalized = self.normalize_text(text)
        
        # Exact match first
        for cmd_key, cmd_config in self.commands.items():
            for phrase in cmd_config.phrases:
                normalized_phrase = self.normalize_text(phrase)
                if normalized == normalized_phrase:
                    return PhraseMatch(
                        cmd_key=cmd_key,
                        cmd_config=cmd_config,
                        matched_phrase=phrase,
                        score=1.0,
                        is_fuzzy=False,
                    )
        
        if not self.router_config.enable_fuzzy:
            return None

        # Fuzzy match against allowlisted phrases only (still safe)
        best: PhraseMatch | None = None
        for cmd_key, cmd_config in self.commands.items():
            for phrase in cmd_config.phrases:
                normalized_phrase = self.normalize_text(phrase)
                if not normalized_phrase:
                    continue
                score = difflib.SequenceMatcher(a=normalized, b=normalized_phrase).ratio()
                if best is None or score > best.score:
                    best = PhraseMatch(
                        cmd_key=cmd_key,
                        cmd_config=cmd_config,
                        matched_phrase=phrase,
                        score=score,
                        is_fuzzy=True,
                    )

        if best is None:
            return None
        if best.score >= self.router_config.fuzzy_threshold:
            return best
        return None
    
    def check_cooldown(self, cmd_key: str, cooldown_seconds: float) -> bool:
        """Check if command is within cooldown period.
        
        Args:
            cmd_key: Command key to check
            cooldown_seconds: Cooldown duration in seconds
            
        Returns:
            True if command is within cooldown (should be blocked), False otherwise
        """
        if cmd_key not in self._last_execution:
            return False
        
        elapsed = time.time() - self._last_execution[cmd_key]
        return elapsed < cooldown_seconds
    
    def record_execution(self, cmd_key: str) -> None:
        """Record command execution timestamp for cooldown tracking.
        
        Args:
            cmd_key: Command key that was executed
        """
        self._last_execution[cmd_key] = time.time()
    
    def get_cooldown_remaining(self, cmd_key: str, cooldown_seconds: float) -> float:
        """Get remaining cooldown time for a command.
        
        Args:
            cmd_key: Command key to check
            cooldown_seconds: Cooldown duration in seconds
            
        Returns:
            Remaining cooldown time in seconds, or 0 if not in cooldown
        """
        if cmd_key not in self._last_execution:
            return 0.0
        
        elapsed = time.time() - self._last_execution[cmd_key]
        remaining = cooldown_seconds - elapsed
        return max(0.0, remaining)
