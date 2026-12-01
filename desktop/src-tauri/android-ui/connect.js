const form = document.querySelector('form')
const server = document.querySelector('#server')
const error = document.querySelector('#error')
const storageKey = 'tiso-server-origin'

server.value = localStorage.getItem(storageKey) ?? ''
server.addEventListener('input', () => { error.hidden = true })

form.addEventListener('submit', event => {
  event.preventDefault()

  let url
  try {
    url = new URL(server.value.trim())
  } catch {
    // The same hint also covers other invalid server URLs.
  }
  if (url?.protocol !== 'https:' || url.username || url.password ||
      url.pathname !== '/' || url.search || url.hash) {
    error.textContent = '请输入 HTTPS 服务地址，例如 https://tiso.example.com'
    error.hidden = false
    return
  }

  server.value = url.origin
  localStorage.setItem(storageKey, url.origin)
  window.location.assign(url.origin + '/')
})
