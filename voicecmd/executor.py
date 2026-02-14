"""Safe command execution with logging."""

from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class ExecutionResult:
    """Result of command execution."""
    command: list[str]
    exit_code: int
    stdout: str
    stderr: str
    timestamp: datetime
    duration_seconds: float


class CommandExecutor:
    """Safely executes allowlisted commands."""
    
    def __init__(self, logger: Optional[logging.Logger] = None):
        """Initialize executor.
        
        Args:
            logger: Logger instance, or None to create default
        """
        self.logger = logger or logging.getLogger(__name__)
    
    def execute(
        self,
        command: list[str],
        timeout: float = 10.0,
        log_output: bool = True,
    ) -> ExecutionResult:
        """Execute a command safely.
        
        Args:
            command: Command array (e.g., ["/bin/echo", "hello"])
            timeout: Timeout in seconds
            log_output: Whether to log command output
            
        Returns:
            ExecutionResult with command details and output
            
        Raises:
            ValueError: If command is empty
        """
        if not command:
            raise ValueError("Command array cannot be empty")
        
        start_time = datetime.now()
        self.logger.info(f"Executing command: {' '.join(command)}")
        
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                timeout=timeout,
                check=False,  # Don't raise on non-zero exit
                text=True,
            )
            
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            exec_result = ExecutionResult(
                command=command,
                exit_code=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
                timestamp=start_time,
                duration_seconds=duration,
            )
            
            if log_output:
                self.logger.info(
                    f"Command completed: exit_code={result.returncode}, "
                    f"duration={duration:.2f}s"
                )
                
                if result.stdout:
                    self.logger.debug(f"stdout: {result.stdout.strip()}")
                
                if result.stderr:
                    self.logger.warning(f"stderr: {result.stderr.strip()}")
            
            return exec_result
            
        except subprocess.TimeoutExpired:
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            self.logger.error(f"Command timed out after {timeout}s")
            
            return ExecutionResult(
                command=command,
                exit_code=-1,
                stdout="",
                stderr=f"Command timed out after {timeout}s",
                timestamp=start_time,
                duration_seconds=duration,
            )
        
        except Exception as e:
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            self.logger.error(f"Command execution failed: {e}")
            
            return ExecutionResult(
                command=command,
                exit_code=-1,
                stdout="",
                stderr=str(e),
                timestamp=start_time,
                duration_seconds=duration,
            )
    
    def execute_with_confirmation(
        self,
        command: list[str],
        prompt: str = "Execute command? [y/N]: ",
    ) -> Optional[ExecutionResult]:
        """Execute command after user confirmation (for CLI mode only).
        
        Args:
            command: Command array to execute
            prompt: Confirmation prompt
            
        Returns:
            ExecutionResult if confirmed and executed, None if cancelled
        """
        self.logger.info(f"Requesting confirmation for: {' '.join(command)}")
        
        try:
            response = input(prompt).strip().lower()
            if response in ("y", "yes"):
                return self.execute(command)
            else:
                self.logger.info("Command execution cancelled by user")
                return None
        except (EOFError, KeyboardInterrupt):
            self.logger.info("Command execution cancelled (interrupt)")
            return None
