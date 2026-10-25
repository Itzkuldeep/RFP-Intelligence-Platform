"""Unified LLM service with Google Gemini as the sole live provider."""
import json
import logging
import re
import time
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field
from rfp_intelligence.config import settings

logger = logging.getLogger("rfp_intelligence.llm.client")

class LLMResponse(BaseModel):
    content: str
    provider: str = "gemini"
    model: str
    fallback_occurred: bool = False
    latency_ms: float = 0.0
    parsed_json: Optional[Any] = None
    is_live: bool = True

class LLMConfigurationError(Exception):
    """Raised when required LLM credentials are not configured."""
    pass

class GeminiError(Exception):
    """Classified Gemini provider failure."""
    def __init__(
        self,
        message: str,
        category: str = "UNKNOWN",
        status_code: Optional[int] = None,
        is_retryable: bool = False,
        is_quota_exhausted: bool = False,
        retry_delay_seconds: Optional[float] = None,
        details: Optional[Any] = None,
    ):
        super().__init__(message)
        self.message = message
        self.category = category
        self.status_code = status_code
        self.is_retryable = is_retryable
        self.is_quota_exhausted = is_quota_exhausted
        self.retry_delay_seconds = retry_delay_seconds
        self.details = details

    def to_dict(self) -> Dict[str, Any]:
        return {
            "error_message": self.message,
            "category": self.category,
            "status_code": self.status_code,
            "is_retryable": self.is_retryable,
            "is_quota_exhausted": self.is_quota_exhausted,
            "retry_delay_seconds": self.retry_delay_seconds,
        }

class LLMService:
    """Manages LLM generation using Google Gemini as primary provider with Groq fallback."""

    def __init__(
        self,
        gemini_api_key: Optional[str] = None,
        gemini_model: Optional[str] = None,
        groq_api_key: Optional[str] = None,
        groq_model: Optional[str] = None,
        max_retries: Optional[int] = None,
        timeout: Optional[int] = None,
        retry_delay: Optional[float] = None,
        gemini_client: Optional[Any] = None,
        groq_client: Optional[Any] = None,
    ):
        self.gemini_key = gemini_api_key if gemini_api_key is not None else settings.GEMINI_API_KEY
        self.gemini_model = gemini_model or settings.GEMINI_MODEL
        self.groq_key = groq_api_key if groq_api_key is not None else settings.GROQ_API_KEY
        self.groq_model = groq_model or settings.GROQ_MODEL
        self.max_retries = max_retries if max_retries is not None else settings.LLM_MAX_RETRIES
        self.timeout = timeout or settings.LLM_TIMEOUT
        self.retry_delay = retry_delay
        self.gemini_client = gemini_client
        self.groq_client = groq_client

        if self.gemini_client is None and self.gemini_key:
            self._init_gemini_client()
        if self.groq_client is None and self.groq_key:
            self._init_groq_client()

    @staticmethod
    def _is_valid_key(key: Optional[str]) -> bool:
        if not key:
            return False
        k = key.strip()
        if k.startswith("your_") or "placeholder" in k.lower() or k == "None":
            return False
        return True

    def _init_gemini_client(self):
        if self._is_valid_key(self.gemini_key):
            try:
                from google import genai
                from google.genai import types
                timeout_ms = int(self.timeout * 1000)
                self.gemini_client = genai.Client(
                    api_key=self.gemini_key,
                    http_options=types.HttpOptions(timeout=timeout_ms),
                )
                logger.info(f"Initialized Gemini client (model={self.gemini_model}, per-attempt timeout={self.timeout}s)")
            except Exception as e:
                logger.warning(f"Could not initialize Google GenAI client: {e}")
                self.gemini_client = None

    def _init_groq_client(self):
        if self._is_valid_key(self.groq_key):
            try:
                from groq import Groq
                self.groq_client = Groq(api_key=self.groq_key, timeout=float(self.timeout))
                logger.info(f"Initialized Groq fallback client (model={self.groq_model}, timeout={self.timeout}s)")
            except Exception as e:
                logger.warning(f"Could not initialize Groq client: {e}")
                self.groq_client = None

    def is_configured(self) -> bool:
        return bool(self.gemini_client is not None or self.groq_client is not None)

    def classify_error(self, exc: Exception) -> GeminiError:
        """Classifies provider exceptions into distinct actionable categories."""
        raw_msg = str(exc)
        # Redact any Google API key pattern from error strings to prevent secrets leakage
        err_msg = re.sub(r"(AIza[0-9A-Za-z-_]{35}|key=[0-9A-Za-z-_]{20,})", "REDACTED_API_KEY", raw_msg)
        lower_msg = err_msg.lower()
        status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)

        # Check for 429 Quota Exhausted vs transient rate limit
        if "429" in err_msg or status_code == 429 or "resource_exhausted" in lower_msg:
            is_exhausted = any(
                term in lower_msg
                for term in [
                    "exceeded your current quota",
                    "free_tier_requests",
                    "per day limit",
                    "quotafailure",
                    "quota exceeded",
                    "billing details",
                    "generaterequestsperday",
                ]
            )
            # Check retryDelay if present
            retry_delay = None
            delay_match = re.search(r"retrydelay['\":\s]+'(\d+)s'", lower_msg)
            if delay_match:
                try:
                    retry_delay = float(delay_match.group(1))
                    if retry_delay > 300:
                        is_exhausted = True
                except Exception:
                    pass

            category = "QUOTA_EXHAUSTED" if is_exhausted else "RATE_LIMITED"
            return GeminiError(
                message=f"Gemini 429: {err_msg}",
                category=category,
                status_code=429,
                is_retryable=not is_exhausted,
                is_quota_exhausted=is_exhausted,
                retry_delay_seconds=retry_delay,
                details=err_msg,
            )

        # Check for 503 UNAVAILABLE
        if "503" in err_msg or status_code == 503 or "unavailable" in lower_msg or "high demand" in lower_msg:
            return GeminiError(
                message=f"Gemini is temporarily unavailable (503): {err_msg}",
                category="SERVICE_UNAVAILABLE",
                status_code=503,
                is_retryable=True,
                is_quota_exhausted=False,
                details=err_msg,
            )

        # Check for 504 DEADLINE_EXCEEDED / Timeout
        if "504" in err_msg or status_code == 504 or "deadline_exceeded" in lower_msg or "timed out" in lower_msg or "timeout" in lower_msg:
            return GeminiError(
                message=f"Gemini request timed out: {err_msg}",
                category="DEADLINE_EXCEEDED",
                status_code=504,
                is_retryable=True,
                is_quota_exhausted=False,
                details=err_msg,
            )

        # Check for Auth / Key errors
        if "401" in err_msg or "403" in err_msg or status_code in (401, 403) or "api_key" in lower_msg or "permission_denied" in lower_msg:
            return GeminiError(
                message=f"Gemini authentication failed (invalid key or permissions): {err_msg}",
                category="AUTHENTICATION_ERROR",
                status_code=status_code or 401,
                is_retryable=False,
                is_quota_exhausted=False,
                details=err_msg,
            )

        # Check for invalid request (400, 404, model not found)
        if "400" in err_msg or "404" in err_msg or status_code in (400, 404) or "not_found" in lower_msg or "invalid_argument" in lower_msg:
            return GeminiError(
                message=f"Gemini invalid request or model access error: {err_msg}",
                category="INVALID_REQUEST",
                status_code=status_code or 400,
                is_retryable=False,
                is_quota_exhausted=False,
                details=err_msg,
            )

        # Network / Connection errors
        if any(term in lower_msg for term in ["connecterror", "connection error", "network", "socket"]):
            return GeminiError(
                message=f"Network error connecting to Gemini API: {err_msg}",
                category="NETWORK_ERROR",
                status_code=None,
                is_retryable=True,
                is_quota_exhausted=False,
                details=err_msg,
            )

        # Default fallback classification
        return GeminiError(
            message=f"Gemini invocation failed: {err_msg}",
            category="UNKNOWN",
            status_code=status_code,
            is_retryable=False,
            is_quota_exhausted=False,
            details=err_msg,
        )

    def _call_groq_fallback(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        json_mode: bool = False,
        temperature: Optional[float] = None,
        reason: str = "",
    ) -> LLMResponse:
        """Execute fast Groq fallback generation."""
        logger.warning(f"Executing Groq fallback ({self.groq_model}) due to: {reason}")
        groq_start = time.time()
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        user_content = prompt
        if json_mode and "json" not in (system_prompt or "").lower() and "json" not in prompt.lower():
            user_content = f"{prompt}\n\nPlease respond in valid JSON format."
        messages.append({"role": "user", "content": user_content})

        temp = temperature if temperature is not None else settings.TEMPERATURE
        groq_kwargs: Dict[str, Any] = {
            "model": self.groq_model,
            "messages": messages,
            "temperature": temp,
            "max_tokens": 4096,
        }
        if json_mode:
            groq_kwargs["response_format"] = {"type": "json_object"}

        groq_resp = self.groq_client.chat.completions.create(**groq_kwargs)
        groq_content = groq_resp.choices[0].message.content or ""
        duration = round((time.time() - groq_start) * 1000, 2)
        parsed = self.parse_json_from_text(groq_content) if json_mode else None
        logger.info(f"Groq fallback succeeded in {duration}ms (model={self.groq_model})")
        return LLMResponse(
            content=groq_content,
            provider="groq",
            model=self.groq_model,
            fallback_occurred=True,
            latency_ms=duration,
            parsed_json=parsed,
            is_live=True,
        )

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        json_mode: bool = False,
        temperature: Optional[float] = None,
    ) -> LLMResponse:
        """Executes LLM call with Gemini as primary, falling back to Groq if Gemini is unavailable or times out."""
        if not self.is_configured():
            raise LLMConfigurationError(
                "Neither GEMINI_API_KEY nor GROQ_API_KEY is configured in environment. "
                "Please configure a valid API key in your .env file."
            )

        temp = temperature if temperature is not None else settings.TEMPERATURE

        # If Gemini is not configured, directly invoke Groq
        if not self.gemini_client and self.groq_client:
            return self._call_groq_fallback(prompt, system_prompt, json_mode, temp, reason="Gemini client unconfigured")

        start_time = time.time()
        overall_budget_s = float(self.timeout * (self.max_retries + 1) + 2.0)
        last_error: Optional[GeminiError] = None

        for attempt in range(1, self.max_retries + 2):
            elapsed = time.time() - start_time
            if elapsed >= overall_budget_s:
                logger.warning(f"Overall LLM budget of {overall_budget_s}s exceeded before attempt {attempt}.")
                break

            try:
                logger.info(f"Calling Gemini ({self.gemini_model}), attempt {attempt}/{self.max_retries + 1}...")
                full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt

                config: Dict[str, Any] = {}
                if json_mode:
                    config["response_mime_type"] = "application/json"
                if temp is not None:
                    config["temperature"] = temp

                response = self.gemini_client.models.generate_content(
                    model=self.gemini_model,
                    contents=full_prompt,
                    config=config if config else None,
                )
                content = response.text or ""
                duration = round((time.time() - start_time) * 1000, 2)
                parsed = self.parse_json_from_text(content) if json_mode else None

                logger.info(f"Gemini call succeeded ({duration}ms, model={self.gemini_model})")
                return LLMResponse(
                    content=content,
                    provider="gemini",
                    model=self.gemini_model,
                    fallback_occurred=False,
                    latency_ms=duration,
                    parsed_json=parsed,
                    is_live=True,
                )
            except Exception as e:
                classified = self.classify_error(e)
                last_error = classified
                duration_so_far = round((time.time() - start_time) * 1000, 2)
                logger.warning(
                    f"Gemini attempt {attempt} failed in {duration_so_far}ms: [{classified.category}] {classified.message} "
                    f"(retryable={classified.is_retryable}, quota_exhausted={classified.is_quota_exhausted})"
                )

                # If Groq fallback is configured, immediately switch on failure without compounding timeouts
                if self.groq_client is not None:
                    return self._call_groq_fallback(prompt, system_prompt, json_mode, temp, reason=classified.message)

                if classified.is_quota_exhausted or not classified.is_retryable:
                    logger.error(f"Failing fast on Gemini {classified.category}: {classified.message}")
                    raise classified

                # If attempts remain and time budget allows, bounded retry
                if attempt <= self.max_retries and (time.time() - start_time + 0.1) < overall_budget_s:
                    sleep_s = self.retry_delay if self.retry_delay is not None else 1.0
                    logger.info(f"Retrying Gemini in {sleep_s}s (attempt {attempt + 1})...")
                    time.sleep(sleep_s)
                else:
                    break

        # If Gemini exhausted all attempts or timed out, try Groq fallback before raising
        if self.groq_client is not None:
            return self._call_groq_fallback(
                prompt,
                system_prompt,
                json_mode,
                temp,
                reason=last_error.message if last_error else "Gemini timeout/deadline exceeded",
            )

        if last_error:
            raise last_error
        raise GeminiError(f"Gemini operation timed out after {round(time.time() - start_time, 2)}s", category="DEADLINE_EXCEEDED")

    @staticmethod
    def parse_json_from_text(text: str) -> Optional[Any]:
        """Safely parse JSON from LLM output, extracting from markdown blocks if present."""
        if not text:
            return None
        text = text.strip()

        def _try_parse(s: str) -> Optional[Any]:
            s = s.strip()
            if not s:
                return None
            for strict in (True, False):
                try:
                    return json.loads(s, strict=strict)
                except Exception:
                    pass
            # Try cleaning trailing commas
            cleaned = re.sub(r",\s*([\]}])", r"\1", s)
            for strict in (True, False):
                try:
                    return json.loads(cleaned, strict=strict)
                except Exception:
                    pass
            return None

        # 1. Direct parse
        direct = _try_parse(text)
        if direct is not None:
            return direct

        # 2. Check for ```json ... ``` code fence
        fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
        if fence_match:
            fenced = _try_parse(fence_match.group(1).strip())
            if fenced is not None:
                return fenced

        # 3. Find first '{' or '[' to matching last '}' or ']'
        brace_match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", text)
        if brace_match:
            braced = _try_parse(brace_match.group(1).strip())
            if braced is not None:
                return braced

        return None

