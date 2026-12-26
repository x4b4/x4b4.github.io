// Keeps this version of Stride, so it opens without internet. Online, the page always comes from the network.
// The build fills in FILES. Boards are never touched here: they live in localStorage.
const FILES = ["assets/bricolage-grotesque-latin-wght-normal-CSj8YlpE.woff2","assets/demoApi-Dng033bu.js","assets/geist-latin-wght-normal-BgDaEnEv.woff2","assets/index-BKF-tMP-.js","assets/index-C4YbdE4M.css","favicon.svg","site.webmanifest"]
const HOME = new URL('./', self.location).href
const PREFIX = `stride:${HOME}:`
const CACHE = PREFIX + "3c6e6f616c74"
const urls = new Set(FILES.map((file) => HOME + file))

self.addEventListener('install', (event) => {
  self.skipWaiting()
  event.waitUntil(
    (async () => {
      const page = await fetch(HOME, { cache: 'reload' })
      const html = await page.clone().text()
      // Just after a release a host can still serve the old page. Don't pair it with new scripts; the next visit tries again.
      if (!page.ok || !FILES.some((file) => file.endsWith('.js') && html.includes(file))) throw new Error('Page and scripts differ')
      const cache = await caches.open(CACHE)
      await cache.addAll([...urls])
      await cache.put(HOME, page)
    })(),
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const old = (await caches.keys()).filter((key) => key.startsWith(PREFIX) && key !== CACHE)
      await Promise.all(old.map((key) => caches.delete(key)))
      await self.clients.claim()
    })(),
  )
})

const saved = async (url) => (await caches.open(CACHE)).match(url, { ignoreVary: true })

self.addEventListener('fetch', (event) => {
  const { request } = event
  // Something shared from another app. It goes after the #, so it never leaves this device.
  if (request.method === 'POST' && request.url === `${HOME}share`) {
    event.respondWith(
      request.formData().then((data) => {
        const given = ['title', 'text', 'url'].map((name) => [name, data.get(name)]).filter(([, value]) => value && typeof value === 'string')
        return Response.redirect(`${HOME}#new?${new URLSearchParams(given.map(([name, value]) => [name, value.slice(0, 20000)]))}`, 303)
      }),
    )
    return
  }
  if (request.method !== 'GET') return
  const { origin, pathname } = new URL(request.url)
  const url = origin + pathname
  if (request.mode === 'navigate' && (url === HOME || url === `${HOME}index.html`)) {
    event.respondWith(fetch(request).catch(async () => (await saved(HOME)) ?? Response.error()))
  } else if (urls.has(url)) {
    event.respondWith(saved(url).then((file) => file ?? fetch(request)))
  }
})
