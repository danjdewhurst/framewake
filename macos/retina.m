// Add a display with two pixels for each point, until this program ends. For a Mac without one.
// clang -fobjc-arc -framework AppKit macos/retina.m -o retina
// The class is in CoreGraphics but not in its headers, so a later macOS can change it. Only tests use it.
#import <AppKit/AppKit.h>

@interface CGVirtualDisplayDescriptor : NSObject
@property(nonatomic, strong) dispatch_queue_t queue;
@property(nonatomic, strong) NSString *name;
@property(nonatomic) uint32_t maxPixelsWide, maxPixelsHigh, serialNum, productID, vendorID;
@property(nonatomic) CGSize sizeInMillimeters;
@end
@interface CGVirtualDisplayMode : NSObject
- (instancetype)initWithWidth:(uint32_t)width height:(uint32_t)height refreshRate:(double)rate;
@end
@interface CGVirtualDisplaySettings : NSObject
@property(nonatomic) uint32_t hiDPI;
@property(nonatomic, strong) NSArray *modes;
@end
@interface CGVirtualDisplay : NSObject
@property(nonatomic, readonly) uint32_t displayID;
- (instancetype)initWithDescriptor:(CGVirtualDisplayDescriptor *)descriptor;
- (BOOL)applySettings:(CGVirtualDisplaySettings *)settings;
@end

int main(void) {
    @autoreleasepool {
        if (!NSClassFromString(@"CGVirtualDisplay")) { fprintf(stderr, "This macOS has no virtual displays\n"); return 1; }
        CGVirtualDisplayDescriptor *about = [NSClassFromString(@"CGVirtualDisplayDescriptor") new];
        about.queue = dispatch_get_main_queue();
        about.name = @"Framewake test";
        about.maxPixelsWide = 2560;
        about.maxPixelsHigh = 1600;
        about.sizeInMillimeters = CGSizeMake(286, 179);
        about.vendorID = 0x4657, about.productID = 1, about.serialNum = 1;
        CGVirtualDisplay *display = [[NSClassFromString(@"CGVirtualDisplay") alloc] initWithDescriptor:about];
        CGVirtualDisplaySettings *settings = [NSClassFromString(@"CGVirtualDisplaySettings") new];
        settings.hiDPI = 1;
        settings.modes = @[[[NSClassFromString(@"CGVirtualDisplayMode") alloc] initWithWidth:1280 height:800 refreshRate:60]];
        if (!display || ![display applySettings:settings]) { fprintf(stderr, "No virtual display\n"); return 1; }
        [NSApplication sharedApplication];
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 2 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{
            CGRect at = CGDisplayBounds(display.displayID);
            CGDisplayModeRef mode = CGDisplayCopyDisplayMode(display.displayID);
            if (!mode) { fprintf(stderr, "The display has no mode\n"); exit(1); }
            printf("{\"x\":%.0f,\"y\":%.0f,\"points\":[%zu,%zu],\"pixels\":[%zu,%zu]}\n", at.origin.x, at.origin.y, CGDisplayModeGetWidth(mode),
                   CGDisplayModeGetHeight(mode), CGDisplayModeGetPixelWidth(mode), CGDisplayModeGetPixelHeight(mode));
            fflush(stdout);
        });
        [NSApp run];
    }
}
