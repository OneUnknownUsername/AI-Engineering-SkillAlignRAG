// Runs before the dashboard, in the notebook's frame or in a browser tab opened from it. It replaces fetch for /api paths: each request is
// written to a hidden notebook text box, which JupyterLab passes to Python as an ordinary widget message,
// and the reply comes back through a second one. No network request is made.
(() => {
  const PART = 1500000; // Characters of base64 per message, below JupyterLab's message size limit.
  const RESEND_MS = 4000;
  // The notebook's hidden text boxes: around this frame, or in the notebook tab that opened this tab. They are
  // looked up each time, because running the notebook cell again replaces them.
  const findBox = () => {
    if (window.frameElement) return window.frameElement.closest('.skillalign-dashboard');
    if (!window.opener || window.opener.closed) return null;
    return [...window.opener.document.querySelectorAll('.skillalign-dashboard')].pop();
  };
  const field = (name) => findBox()?.querySelector(`.skillalign-${name} textarea`);
  const client = Math.random().toString(36).slice(2);
  const pending = new Map();
  let count = 0;
  let lastReply = '';
  let lastSent = 0;
  let timer = null;

  function send() {
    lastSent = Date.now();
    const request = field('request');
    if (!request) return; // The notebook is reloading or its cell is running again: poll() sends it later.
    request.value = JSON.stringify({ client, pending: [...pending.values()].map((p) => p.message) });
    request.dispatchEvent(new request.ownerDocument.defaultView.Event('input', { bubbles: true }));
  }

  // Pending requests are sent together each time and Python answers each id once, so a message that the
  // notebook merges or drops loses nothing.
  function poll() {
    const text = field('reply')?.value ?? lastReply;
    if (text !== lastReply) {
      lastReply = text;
      let answered = false;
      for (const reply of JSON.parse(text || '[]')) {
        const waiting = pending.get(reply.id);
        if (waiting) {
          pending.delete(reply.id);
          waiting.resolve(reply);
          answered = true;
        }
      }
      if (answered) send(); // Lets Python forget these replies, and clears a password from the box.
    }
    if (pending.size && Date.now() - lastSent > RESEND_MS) send();
    if (!pending.size) {
      clearInterval(timer);
      timer = null;
    }
  }

  function ask(message, signal) {
    return new Promise((resolve, reject) => {
      const id = `${client}-${(count += 1)}`;
      const cancel = () => {
        pending.delete(id);
        reject(new DOMException('Cancelled', 'AbortError'));
      };
      if (signal?.aborted) {
        cancel();
        return;
      }
      signal?.addEventListener('abort', cancel, { once: true });
      pending.set(id, {
        message: { ...message, id },
        resolve: (reply) => {
          signal?.removeEventListener('abort', cancel);
          resolve(reply);
        },
      });
      send();
      timer ??= setInterval(poll, 60);
    });
  }

  const toBase64 = (bytes) => {
    let text = '';
    for (let i = 0; i < bytes.length; i += 32768) text += String.fromCharCode(...bytes.subarray(i, i + 32768));
    return btoa(text);
  };

  const open = window.frameElement && findBox()?.querySelector('.skillalign-open');
  if (open) {
    open.onclick = () => {
      const tab = window.parent.open('', '_blank');
      if (!tab) {
        window.parent.alert('The browser blocked the new tab. Allow pop-ups for this site, then try again.');
        return;
      }
      tab.document.write(window.frameElement.srcdoc);
      tab.document.close();
    };
  }

  const networkFetch = window.fetch.bind(window);
  window.fetch = async (path, options = {}) => {
    if (typeof path !== 'string' || !path.startsWith('/api/')) return networkFetch(path, options);
    const { signal, method = 'GET' } = options;
    const message = { method, path };
    if (options.body != null) {
      const body = new Response(options.body); // Encodes a form with its files as a browser would.
      message.type = options.body instanceof FormData ? body.headers.get('Content-Type') : 'application/json';
      const bytes = new Uint8Array(await body.arrayBuffer());
      const step = (PART / 4) * 3; // A multiple of 3, so each part is complete base64.
      if (bytes.length <= step) {
        message.data = toBase64(bytes);
      } else {
        message.transfer = `${client}-t${(count += 1)}`;
        for (let part = 0; part * step < bytes.length; part += 1) {
          const data = toBase64(bytes.subarray(part * step, (part + 1) * step));
          const reply = await ask({ transfer: message.transfer, part, data }, signal);
          if (reply.status !== 200) return new Response(reply.body, { status: reply.status });
        }
      }
    }
    const reply = await ask(message, signal);
    return new Response(reply.body, { status: reply.status, headers: { 'Content-Type': 'application/json' } });
  };
})();
