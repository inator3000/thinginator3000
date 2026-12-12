import { downloadBlob } from '@inator3000/ui-kit/runtime'
import { attachmentName } from './imports'

/** A CSV export's response saved as the file its headers name. */
export async function saveCsv(response: Response): Promise<void> {
  const name = attachmentName(response.headers.get('content-disposition'), 'things.csv')
  downloadBlob(await response.blob(), name)
}
