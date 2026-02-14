"""Unit tests for phrase router."""

import time
import unittest

from voicecmd.config import CommandConfig
from voicecmd.router import PhraseRouter


class TestPhraseRouter(unittest.TestCase):
    """Test cases for PhraseRouter."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.commands = {
            "test_cmd1": CommandConfig(
                phrases=["turn on light", "light on"],
                command=["/bin/echo", "light_on"],
                cooldown_seconds=2.0,
            ),
            "test_cmd2": CommandConfig(
                phrases=["switch to tv"],
                command=["/bin/echo", "tv"],
                cooldown_seconds=1.0,
            ),
        }
        self.router = PhraseRouter(self.commands)
    
    def test_normalize_text_lowercase(self):
        """Test text is converted to lowercase."""
        result = PhraseRouter.normalize_text("TURN ON LIGHT")
        self.assertEqual(result, "turn on light")
    
    def test_normalize_text_strip_whitespace(self):
        """Test leading/trailing whitespace is removed."""
        result = PhraseRouter.normalize_text("  turn on light  ")
        self.assertEqual(result, "turn on light")
    
    def test_normalize_text_remove_punctuation(self):
        """Test punctuation is removed."""
        result = PhraseRouter.normalize_text("Turn on light!")
        self.assertEqual(result, "turn on light")
        
        result = PhraseRouter.normalize_text("Turn on light?")
        self.assertEqual(result, "turn on light")
        
        result = PhraseRouter.normalize_text("Turn on, light.")
        self.assertEqual(result, "turn on light")
    
    def test_normalize_text_collapse_spaces(self):
        """Test multiple spaces are collapsed to single space."""
        result = PhraseRouter.normalize_text("turn  on   light")
        self.assertEqual(result, "turn on light")
    
    def test_normalize_text_combined(self):
        """Test all normalization rules together."""
        result = PhraseRouter.normalize_text("  TURN  On,  Light!  ")
        self.assertEqual(result, "turn on light")
    
    def test_match_phrase_exact_match(self):
        """Test exact phrase matching."""
        result = self.router.match_phrase("turn on light")
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.cmd_key, "test_cmd1")
        self.assertEqual(result.cmd_config.command, ["/bin/echo", "light_on"])
        self.assertFalse(result.is_fuzzy)
        self.assertEqual(result.score, 1.0)
    
    def test_match_phrase_with_normalization(self):
        """Test matching works after normalization."""
        result = self.router.match_phrase("TURN ON LIGHT!")
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.cmd_key, "test_cmd1")
    
    def test_match_phrase_multiple_phrases(self):
        """Test matching against multiple phrase variants."""
        result1 = self.router.match_phrase("turn on light")
        self.assertIsNotNone(result1)
        assert result1 is not None
        self.assertEqual(result1.cmd_key, "test_cmd1")
        
        result2 = self.router.match_phrase("light on")
        self.assertIsNotNone(result2)
        assert result2 is not None
        self.assertEqual(result2.cmd_key, "test_cmd1")
    
    def test_match_phrase_no_match(self):
        """Test no match returns None."""
        result = self.router.match_phrase("unknown command")
        self.assertIsNone(result)
    
    def test_match_phrase_different_commands(self):
        """Test matching different commands."""
        result1 = self.router.match_phrase("turn on light")
        assert result1 is not None
        self.assertEqual(result1.cmd_key, "test_cmd1")
        
        result2 = self.router.match_phrase("switch to tv")
        assert result2 is not None
        self.assertEqual(result2.cmd_key, "test_cmd2")

    def test_match_phrase_targeted_normalization_switch_two_tv(self):
        """Test targeted normalization handles common homophones."""
        result = self.router.match_phrase("switch two tv")
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.cmd_key, "test_cmd2")
    
    def test_cooldown_not_in_cooldown(self):
        """Test command not in cooldown initially."""
        in_cooldown = self.router.check_cooldown("test_cmd1", 2.0)
        self.assertFalse(in_cooldown)
    
    def test_cooldown_within_period(self):
        """Test command is in cooldown after execution."""
        self.router.record_execution("test_cmd1")
        in_cooldown = self.router.check_cooldown("test_cmd1", 2.0)
        self.assertTrue(in_cooldown)
    
    def test_cooldown_after_period(self):
        """Test command is not in cooldown after period expires."""
        self.router.record_execution("test_cmd1")
        time.sleep(0.1)  # Small delay
        # With very short cooldown, should not be blocked
        in_cooldown = self.router.check_cooldown("test_cmd1", 0.05)
        self.assertFalse(in_cooldown)
    
    def test_cooldown_remaining_zero(self):
        """Test cooldown remaining is zero when not executed."""
        remaining = self.router.get_cooldown_remaining("test_cmd1", 2.0)
        self.assertEqual(remaining, 0.0)
    
    def test_cooldown_remaining_nonzero(self):
        """Test cooldown remaining is positive after execution."""
        self.router.record_execution("test_cmd1")
        remaining = self.router.get_cooldown_remaining("test_cmd1", 2.0)
        self.assertGreater(remaining, 0.0)
        self.assertLessEqual(remaining, 2.0)
    
    def test_cooldown_per_command(self):
        """Test cooldowns are tracked independently per command."""
        self.router.record_execution("test_cmd1")
        
        # test_cmd1 should be in cooldown
        self.assertTrue(self.router.check_cooldown("test_cmd1", 2.0))
        
        # test_cmd2 should not be in cooldown
        self.assertFalse(self.router.check_cooldown("test_cmd2", 2.0))


if __name__ == "__main__":
    unittest.main()
