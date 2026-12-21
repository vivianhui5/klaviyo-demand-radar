/**
 * A lazy page's script or stylesheet failed to load. After a redeploy the hashed
 * file names change, so a tab opened before it asks for files that are gone.
 * Each browser words it differently.
 */
const CHUNK_ERROR =
  /dynamically imported module|importing a module script failed|unable to preload css|loading (css )?chunk/i;

export function isChunkLoadError(error: unknown): boolean {
  return error instanceof Error && CHUNK_ERROR.test(error.message);
}
