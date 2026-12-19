import { useRef, useState } from "react";
import {
  b64urlToBytes,
  bytesToB64url,
  csrfToken,
  stripNulls,
} from "../webauthn.js";

// Unified login: submit a username, the server replies whether the user has a passkey
// (prompt WebAuthn navigator.credentials.get) or gets a magic link emailed. Endpoint
// URLs + `next` come from data-* props.
//
// Every step shows what is happening, and the form is locked while one runs, so a
// second tap cannot start a second passkey check (that replaced the first challenge
// and failed with "Wrong challenge in response").
//
// There is deliberately no pause before navigator.credentials.get: Safari only shows
// the passkey sheet shortly after the user's tap. The "Found you" card renders while
// the challenge is fetched, so it is on screen before the sheet appears.

const STEPS = {
  looking: { title: "Looking you up…" },
  // The lookup and the email are one request, so a slow lookup is usually the email.
  slow: {
    title: "Still working…",
    detail: "If your account signs in by email, your link is being sent now.",
  },
  preparing: {
    title: "Found you",
    detail: "Your device will ask for Face ID, Touch ID or your passkey in a moment.",
  },
  waiting: {
    title: "Waiting for your passkey",
    detail: "Approve the request on your device to continue.",
  },
  verifying: { title: "Checking your passkey…" },
  signedIn: { title: "Signed in", detail: "Taking you there…" },
};

function Status({ step, username }) {
  const s = STEPS[step];
  return (
    <div className="text-center py-3" role="status" aria-live="polite">
      <div className="spinner-border text-primary mb-3" aria-hidden="true"></div>
      <h5 className="mb-1">
        {s.title}
        {step === "preparing" && username ? `, ${username}` : ""}
      </h5>
      {s.detail && <p className="text-muted mb-0">{s.detail}</p>}
    </div>
  );
}

export default function UnifiedLogin({
  loginUrl,
  authBeginUrl,
  authCompleteUrl,
  next = "",
}) {
  const [username, setUsername] = useState("");
  const [step, setStep] = useState("form"); // form | a key of STEPS | emailed | retry
  const [message, setMessage] = useState(null); // { text, error }
  const busy = useRef(false); // a hard stop for double taps, before React re-renders

  function fail(text) {
    setMessage({ text, error: true });
    setStep("form");
  }

  async function handlePasskeyLogin(user) {
    setMessage(null);
    setStep("preparing");
    let data;
    try {
      const challengeResp = await fetch(authBeginUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/x-www-form-urlencoded",
          "X-CSRFToken": csrfToken(),
        },
        body: new URLSearchParams({ username: user }),
      });
      data = await challengeResp.json();
    } catch {
      fail("Could not start the passkey check. Please try again.");
      return;
    }

    const publicKey = data.public_key;
    // Drop fido2's null optional fields (hints, transports, ...) before decoding.
    stripNulls(publicKey);
    // The server sends snake_case; the WebAuthn API wants camelCase. Converting
    // allow_credentials is essential — without it get() has no credential to target
    // and fails with NotAllowedError.
    if (publicKey.allow_credentials) {
      publicKey.allowCredentials = publicKey.allow_credentials;
      delete publicKey.allow_credentials;
    }
    if (publicKey.rp_id) {
      publicKey.rpId = publicKey.rp_id;
      delete publicKey.rp_id;
    }
    if (publicKey.user_verification) {
      publicKey.userVerification = publicKey.user_verification;
      delete publicKey.user_verification;
    }
    if (publicKey.challenge) {
      publicKey.challenge = b64urlToBytes(publicKey.challenge);
    }
    if (publicKey.allowCredentials) {
      for (const cred of publicKey.allowCredentials) {
        if (cred.id) cred.id = b64urlToBytes(cred.id);
      }
    }

    let credential;
    try {
      setStep("waiting");
      credential = await navigator.credentials.get({ publicKey });
    } catch (err) {
      // NotAllowedError: cancelled, timed out, or Safari wanted a fresh tap.
      setMessage({
        text:
          err && err.name === "NotAllowedError"
            ? "The passkey request was cancelled or timed out."
            : "Your device could not use the passkey.",
        error: true,
      });
      setStep("retry");
      return;
    }

    setStep("verifying");
    try {
      const encoded = {
        id: credential.id,
        rawId: bytesToB64url(credential.rawId),
        response: {
          clientDataJSON: bytesToB64url(credential.response.clientDataJSON),
          authenticatorData: bytesToB64url(credential.response.authenticatorData),
          signature: bytesToB64url(credential.response.signature),
          userHandle: credential.response.userHandle
            ? bytesToB64url(credential.response.userHandle)
            : null,
        },
        type: credential.type,
      };
      const verifyResp = await fetch(authCompleteUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken(),
        },
        body: JSON.stringify(encoded),
      });
      const verifyData = await verifyResp.json();
      if (verifyData.status === "OK") {
        setStep("signedIn");
        window.location.href = verifyData.redirect_url;
      } else {
        setMessage({
          text: verifyData.message || "That passkey was not accepted.",
          error: true,
        });
        setStep("retry");
      }
    } catch {
      setMessage({
        text: "Could not check the passkey. Please try again.",
        error: true,
      });
      setStep("retry");
    }
  }

  async function submit(e) {
    e.preventDefault();
    if (busy.current || step !== "form") return; // one lookup at a time
    busy.current = true;
    setMessage(null);
    setStep("looking");
    const slow = setTimeout(
      () => setStep((s) => (s === "looking" ? "slow" : s)),
      1500,
    );
    try {
      const resp = await fetch(loginUrl, {
        method: "POST",
        headers: {
          "X-Requested-With": "XMLHttpRequest",
          "X-CSRFToken": csrfToken(),
          "Content-Type": "application/x-www-form-urlencoded",
        },
        body: new URLSearchParams({ username, next }),
      });
      clearTimeout(slow);
      if (resp.status === 403) {
        fail("Security error. Please refresh the page and try again.");
        return;
      }
      const data = await resp.json();
      if (!resp.ok) {
        fail(data.message || "Something went wrong. Please try again.");
      } else if (data.action === "prompt_passkey") {
        await handlePasskeyLogin(username);
      } else if (data.action === "magic_link_sent") {
        setStep("emailed"); // the card says it all, so no second success message
      } else {
        fail(data.message || "Something went wrong. Please try again.");
      }
    } catch {
      clearTimeout(slow);
      fail("An error occurred. Please try again.");
    } finally {
      busy.current = false;
    }
  }

  function startOver() {
    setMessage(null);
    setStep("form");
  }

  return (
    <div className="container mt-5">
      <div className="row justify-content-center">
        <div className="col-md-6">
          <div className="card">
            <div className="card-body">
              <h2 className="card-title text-center">Login</h2>

              {message && (
                <div
                  className={`alert ${message.error ? "alert-danger" : "alert-success"}`}
                  role={message.error ? "alert" : "status"}
                >
                  {message.text}
                </div>
              )}

              {STEPS[step] && <Status step={step} username={username} />}

              {step === "emailed" && (
                <div className="text-center py-2">
                  <div className="display-6 mb-2" aria-hidden="true">
                    ✉️
                  </div>
                  <h5 className="mb-1">Check your email</h5>
                  <p className="text-muted mb-3">
                    Open the link on this device. It works for 15 minutes, and it can
                    land in spam.
                  </p>
                  <button
                    type="button"
                    className="btn btn-outline-secondary w-100"
                    onClick={startOver}
                  >
                    Use a different username
                  </button>
                </div>
              )}

              {step === "retry" && (
                <div className="d-grid gap-2">
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => handlePasskeyLogin(username)}
                  >
                    Try the passkey again
                  </button>
                  <button
                    type="button"
                    className="btn btn-outline-secondary"
                    onClick={startOver}
                  >
                    Start over
                  </button>
                </div>
              )}

              {step === "form" && (
                <form onSubmit={submit}>
                  <div className="mb-3">
                    <label htmlFor="id_username" className="form-label">
                      Username
                    </label>
                    <input
                      type="text"
                      className="form-control"
                      id="id_username"
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      autoComplete="username"
                      autoCapitalize="none"
                      autoCorrect="off"
                      spellCheck="false"
                      required
                    />
                  </div>
                  <button type="submit" className="btn btn-primary w-100">
                    Continue
                  </button>
                </form>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
