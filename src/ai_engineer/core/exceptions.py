"""Typed failures used to make recovery and API behavior explicit."""


class AIEngineerError(Exception):
    """Base error for expected platform failures."""


class ConfigurationError(AIEngineerError):
    """Configuration is invalid or incomplete."""


class RepositoryError(AIEngineerError):
    """Repository ingestion or Git operation failed."""


class SecurityViolation(AIEngineerError):
    """A security policy rejected an operation."""


class PathViolation(SecurityViolation):
    """A path escaped or targeted a protected workspace location."""


class CommandRejected(SecurityViolation):
    """A command was not allowed by the execution policy."""


class SandboxUnavailable(AIEngineerError):
    """No supported execution sandbox is available."""


class SandboxTimeout(AIEngineerError):
    """A sandboxed command exceeded its deadline."""


class ProviderError(AIEngineerError):
    """An LLM provider call failed."""


class ProviderUnavailable(ProviderError):
    """The configured provider is unavailable or unauthenticated."""


class MalformedModelOutput(ProviderError):
    """A provider did not return the requested structured output."""


class BudgetExceeded(AIEngineerError):
    """A configured resource budget was exhausted."""


class InvalidStateTransition(AIEngineerError):
    """The run state machine rejected a transition."""


class PatchError(AIEngineerError):
    """A patch was empty, malformed, unsafe, or could not be applied."""


class RunCancelled(AIEngineerError):
    """The run was cancelled cooperatively."""


class PersistenceError(AIEngineerError):
    """Run data could not be persisted."""
