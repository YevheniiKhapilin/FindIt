import AppKit
for n in [16,32,64,128,256,512,1024,180] {
    let b=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:n,pixelsHigh:n,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
    NSGraphicsContext.saveGraphicsState()
    let ctx=NSGraphicsContext(bitmapImageRep:b)!
    NSGraphicsContext.current=ctx
    ctx.cgContext.scaleBy(x:CGFloat(n)/1024,y:CGFloat(n)/1024)
    let bg=NSBezierPath(roundedRect:NSRect(x:58,y:58,width:908,height:908),xRadius:205,yRadius:205)
    NSGradient(starting:NSColor(srgbRed:0.18,green:0.22,blue:0.20,alpha:1),ending:NSColor(srgbRed:0.035,green:0.045,blue:0.05,alpha:1))!.draw(in:bg,angle:-75)
    NSColor(srgbRed:0.49,green:0.97,blue:0.61,alpha:1).set()
    NSBezierPath(ovalIn:NSRect(x:377,y:377,width:270,height:270)).fill()
    ctx.cgContext.translateBy(x:512,y:512)
    for _ in 0..<4 {
        let line=NSBezierPath()
        line.move(to:NSPoint(x:-289,y:-125))
        line.line(to:NSPoint(x:-289,y:-202))
        line.curve(to:NSPoint(x:-202,y:-289),controlPoint1:NSPoint(x:-289,y:-255),controlPoint2:NSPoint(x:-255,y:-289))
        line.line(to:NSPoint(x:-125,y:-289))
        line.lineWidth=70;line.lineCapStyle = .round;line.stroke()
        ctx.cgContext.rotate(by:.pi/2)
    }
    NSGraphicsContext.restoreGraphicsState()
    let bytes=b.representation(using:.png,properties:[:])!
    if n==180 { try! bytes.write(to:URL(fileURLWithPath:"web/touch.png"));continue }
    for scale in [1,2] where [16,32,128,256,512].contains(n/scale) {
        let size=n/scale
        let suffix=scale==1 ? "" : "@2x"
        try! bytes.write(to:URL(fileURLWithPath:".build/FindIt.iconset/icon_\(size)x\(size)\(suffix).png"))
    }
}
