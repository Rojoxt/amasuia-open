import { FilesetResolver, HandLandmarker } from '@mediapipe/tasks-vision'
import loader from '/node_modules/@mediapipe/tasks-vision/wasm/vision_wasm_internal.js?url'
import binary from '/node_modules/@mediapipe/tasks-vision/wasm/vision_wasm_internal.wasm?url'
import basicLoader from '/node_modules/@mediapipe/tasks-vision/wasm/vision_wasm_nosimd_internal.js?url'
import basicBinary from '/node_modules/@mediapipe/tasks-vision/wasm/vision_wasm_nosimd_internal.wasm?url'

export const connections = HandLandmarker.HAND_CONNECTIONS

export async function openDetector() {
  const simd = await FilesetResolver.isSimdSupported()
  return HandLandmarker.createFromOptions({
    wasmLoaderPath: simd ? loader : basicLoader,
    wasmBinaryPath: simd ? binary : basicBinary,
  }, {
    baseOptions: { modelAssetPath: `${import.meta.env.BASE_URL}models/hand_landmarker.task` },
    runningMode: 'VIDEO',
    numHands: 2,
  })
}
