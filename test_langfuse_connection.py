
from langfuse import Langfuse

client = Langfuse()

try:
    if client.auth_check():
        print("SUCCESS: Langfuse authentication verified!")

        with client.start_as_current_observation(
            as_type="span",
            name="fraud-platform-connection-test"
        ) as span:
            span.update(output="Connection test successful")

        client.flush()
        print("SUCCESS: Test trace submitted.")
    else:
        print("FAILED: Authentication check returned False.")

except Exception as exc:
    print(f"FAILED: {type(exc).__name__}: {exc}")

finally:
    client.shutdown()
