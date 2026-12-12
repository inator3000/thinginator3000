// Files added to a Thing's card one at a time, as many as it has room for.
import { requestFailureMessage } from '@inator3000/ui-kit/api'

/** Sends each file that fits in turn, saying how far it got; returns the files
 * that went in and what did not ("Only 2 more photos fit.", "a.pdf: too large"). */
export async function uploadEach(
  files: readonly File[],
  room: number,
  noun: string,
  send: (file: File) => Promise<unknown>,
  progress: (text: string) => void,
): Promise<{ added: File[]; problems: string[] }> {
  const problems: string[] = []
  if (room <= 0) problems.push(`No room for more ${noun}s.`)
  else if (files.length > room) {
    problems.push(`Only ${room} more ${room === 1 ? `${noun} fits` : `${noun}s fit`}.`)
  }
  const batch = files.slice(0, Math.max(room, 0))
  const added: File[] = []
  for (const [index, file] of batch.entries()) {
    progress(batch.length > 1 ? `Uploading ${index + 1} of ${batch.length}…` : 'Uploading…')
    try {
      await send(file)
      added.push(file)
    } catch (error) {
      problems.push(`${file.name}: ${requestFailureMessage(error, 'could not be added')}`)
    }
  }
  progress('')
  return { added, problems }
}
