const boundary = new TextEncoder().encode('--frame')
const headerEnd = new Uint8Array([13, 10, 13, 10])

function find(bytes, sequence, start = 0) {
  outer: for (let i = start; i <= bytes.length - sequence.length; i++) {
    for (let j = 0; j < sequence.length; j++) {
      if (bytes[i + j] !== sequence[j]) continue outer
    }
    return i
  }
  return -1
}

export async function* jpegFrames(reader) {
  let buffer = new Uint8Array()
  let jpegLength = 0
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) return
      const joined = new Uint8Array(buffer.length + value.length)
      joined.set(buffer)
      joined.set(value, buffer.length)
      buffer = joined
      while (buffer.length) {
        if (jpegLength) {
          if (buffer.length < jpegLength) break
          yield buffer.subarray(0, jpegLength)
          buffer = buffer.subarray(jpegLength)
          jpegLength = 0
          continue
        }
        const start = find(buffer, boundary)
        if (start < 0) {
          buffer = buffer.slice(-(boundary.length - 1))
          break
        }
        buffer = buffer.subarray(start)
        const end = find(buffer, headerEnd, boundary.length)
        if (end < 0) break
        const header = new TextDecoder().decode(buffer.subarray(boundary.length, end))
        buffer = buffer.subarray(end + headerEnd.length)
        if (/Content-Type:\s*image\/jpeg/i.test(header)) {
          jpegLength = Number(header.match(/Content-Length:\s*(\d+)/i)?.[1])
          if (!Number.isSafeInteger(jpegLength) || jpegLength < 1 || jpegLength > 16 * 1024 * 1024) {
            throw new Error('Longitud de fotograma inválida')
          }
        }
      }
    }
  } finally {
    reader.releaseLock()
  }
}
