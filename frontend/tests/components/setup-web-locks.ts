// happy-dom has no Web Locks, as a browser on plain http has none; there the
// kit's sign-in and refresh wait 0.1 s for other tabs. The specs stand for a
// browser over HTTPS, so they get the lock: one holder of a name at a time.
const held = new Map<string, Promise<unknown>>()

type Granted = (lock: { name: string; mode: string }) => unknown

if (!navigator.locks?.request) {
  Object.defineProperty(navigator, 'locks', {
    configurable: true,
    value: {
      request(name: string, options: unknown, callback?: Granted) {
        const granted = (callback ?? options) as Granted
        const run = () => granted({ name, mode: 'exclusive' })
        const before = held.get(name)
        const done = before ? before.then(run, run) : (async () => run())()
        held.set(name, done)
        const release = () => {
          if (held.get(name) === done) held.delete(name)
        }
        done.then(release, release)
        return done
      },
    },
  })
}
