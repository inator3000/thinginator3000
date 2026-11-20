// What a spec that measures waits for instead of a fixed time: every
// transition and animation on the page that ends, to its end. A change made
// just before has started its transitions by then (`getAnimations` works the
// style out there and then); one that loops for ever, a spinner, is not
// waited for.
export async function transitionsEnded() {
  const ending = () =>
    document
      .getAnimations()
      .filter((animation) => animation.effect?.getComputedTiming().endTime !== Infinity)
  for (let running = ending(); running.length; running = ending())
    await Promise.allSettled(running.map((animation) => animation.finished))
}
