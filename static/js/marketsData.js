/**
 * marketsData.js — Data loader for Markets tile.
 * Fetches markets_display.json from the Odysseus API.
 */

export async function _loadJsonFromServer(url) {
  const token = localStorage.getItem('odysseus_token') ||
                sessionStorage.getItem('odysseus_token') ||
                document.cookie.match('(?:^|; )odysseus_token=([^;]*)')?.[1];

  const headers = {};
  if (token) {
    headers['Authorization'] = 'Bearer ' + token;
  }

  const response = await fetch(url, { headers });
  if (!response.ok) {
    throw new Error('HTTP ' + response.status + ' ' + response.statusText);
  }
  return await response.json();
}