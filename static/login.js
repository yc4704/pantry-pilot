document.getElementById('login').addEventListener('submit', async event => {
  event.preventDefault();
  const button = event.target.querySelector('button');
  const input = document.getElementById('passcode');
  const message = document.getElementById('message');
  button.disabled = true; message.textContent = '';
  try {
    const response = await fetch('/auth/login', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({passcode: input.value})});
    const body = await response.json();
    if (!response.ok) throw new Error(body.detail || 'Unable to sign in.');
    input.value = '';
    location.replace('/mobile');
  } catch (error) {
    message.textContent = error.message || 'Cannot reach the server. Please retry.';
  } finally { button.disabled = false; }
});
