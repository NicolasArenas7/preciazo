// Une varias imágenes en un video vertical MP4 (H.264), con acercamiento lento
// y fundido entre escenas. Lo usa redes.py; solo funciona en macOS.
//
// Uso: video salida.mp4 escena1.png 2.0 escena2.png 3.0 ...
//      (cada imagen va seguida de su duración en segundos)
import AVFoundation
import CoreGraphics
import Foundation
import ImageIO

let args = CommandLine.arguments
guard args.count >= 4, (args.count - 2) % 2 == 0 else {
    FileHandle.standardError.write("Uso: video salida.mp4 imagen segundos [imagen segundos ...]\n".data(using: .utf8)!)
    exit(2)
}

let salida = URL(fileURLWithPath: args[1])
var escenas: [(CGImage, Double)] = []
var i = 2
while i < args.count {
    guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: args[i]) as CFURL, nil),
          let img = CGImageSourceCreateImageAtIndex(src, 0, nil),
          let dur = Double(args[i + 1]) else {
        FileHandle.standardError.write("No se pudo leer \(args[i])\n".data(using: .utf8)!)
        exit(1)
    }
    escenas.append((img, dur))
    i += 2
}

let ancho = escenas[0].0.width
let alto = escenas[0].0.height
let fps = 30
let fundido = 0.35   // segundos de mezcla al entrar cada escena
let zoom = 0.05      // acercamiento total durante una escena

try? FileManager.default.removeItem(at: salida)
let writer = try! AVAssetWriter(outputURL: salida, fileType: .mp4)
let input = AVAssetWriterInput(mediaType: .video, outputSettings: [
    AVVideoCodecKey: AVVideoCodecType.h264,
    AVVideoWidthKey: ancho,
    AVVideoHeightKey: alto,
    AVVideoCompressionPropertiesKey: [AVVideoAverageBitRateKey: 6_000_000],
])
input.expectsMediaDataInRealTime = false
let adaptador = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input, sourcePixelBufferAttributes: [
    kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
    kCVPixelBufferWidthKey as String: ancho,
    kCVPixelBufferHeightKey as String: alto,
])
writer.add(input)
guard writer.startWriting() else {
    FileHandle.standardError.write("No se pudo crear el video: \(String(describing: writer.error))\n".data(using: .utf8)!)
    exit(1)
}
writer.startSession(atSourceTime: .zero)

// Inicio de cada escena en segundos.
var inicios: [Double] = []
var total = 0.0
for (_, d) in escenas {
    inicios.append(total)
    total += d
}

func dibujar(_ ctx: CGContext, _ n: Int, _ t: Double, _ alfa: CGFloat) {
    let (img, dur) = escenas[n]
    let avance = (t - inicios[n]) / dur
    let s = CGFloat(1 + zoom * avance)
    let w = CGFloat(ancho) * s
    let h = CGFloat(alto) * s
    ctx.setAlpha(alfa)
    ctx.draw(img, in: CGRect(x: (CGFloat(ancho) - w) / 2, y: (CGFloat(alto) - h) / 2, width: w, height: h))
}

let cuadros = Int(total * Double(fps))
let color = CGColorSpaceCreateDeviceRGB()
for f in 0..<cuadros {
    let t = Double(f) / Double(fps)
    var n = escenas.count - 1
    for k in 0..<escenas.count where t < inicios[k] + escenas[k].1 {
        n = k
        break
    }
    while !input.isReadyForMoreMediaData { usleep(2000) }
    var buffer: CVPixelBuffer?
    CVPixelBufferPoolCreatePixelBuffer(nil, adaptador.pixelBufferPool!, &buffer)
    guard let pb = buffer else { continue }
    CVPixelBufferLockBaseAddress(pb, [])
    let ctx = CGContext(
        data: CVPixelBufferGetBaseAddress(pb), width: ancho, height: alto, bitsPerComponent: 8,
        bytesPerRow: CVPixelBufferGetBytesPerRow(pb), space: color,
        bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue)!
    ctx.interpolationQuality = .high
    let local = t - inicios[n]
    if n > 0 && local < fundido {
        dibujar(ctx, n - 1, t, 1)
        dibujar(ctx, n, t, CGFloat(local / fundido))
    } else {
        dibujar(ctx, n, t, 1)
    }
    CVPixelBufferUnlockBaseAddress(pb, [])
    adaptador.append(pb, withPresentationTime: CMTime(value: CMTimeValue(f), timescale: CMTimeScale(fps)))
}

input.markAsFinished()
let fin = DispatchSemaphore(value: 0)
writer.finishWriting { fin.signal() }
fin.wait()
if writer.status != .completed {
    FileHandle.standardError.write("El video no se completó: \(String(describing: writer.error))\n".data(using: .utf8)!)
    exit(1)
}
