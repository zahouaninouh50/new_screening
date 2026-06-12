import time
import logging
import requests
from urllib3.exceptions import NameResolutionError

logger = logging.getLogger(__name__)

def retry_network_call(max_attempts=3, backoff_base=2):
    """
    Decorator that catches connection errors, timeouts, name resolution errors,
    and other generic network exceptions, retrying with exponential backoff.
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            last_exception = None
            delay = 1
            for attempt in range(max_attempts):
                try:
                    return func(*args, **kwargs)
                except (requests.exceptions.ConnectionError,
                        requests.exceptions.Timeout,
                        requests.exceptions.HTTPError,
                        NameResolutionError) as exc:
                    last_exception = exc
                except Exception as exc:
                    exc_str = str(exc).lower()
                    is_net = any(err in exc_str for err in [
                        "connection", "timeout", "nameresolutionerror",
                        "failed to resolve", "max retries exceeded", "getaddrinfo failed"
                    ])
                    if is_net:
                        last_exception = exc
                    else:
                        raise exc

                if last_exception:
                    if attempt < max_attempts - 1:
                        logger.warning(
                            "Network call failed (attempt %d/%d). Retrying in %ds. Error: %s",
                            attempt + 1, max_attempts, delay, last_exception
                        )
                        time.sleep(delay)
                        delay *= backoff_base
                    else:
                        break
            if last_exception:
                raise last_exception
            raise Exception("Network call failed after maximum retries.")
        return wrapper
    return decorator
