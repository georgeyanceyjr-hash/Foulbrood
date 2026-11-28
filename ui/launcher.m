/* FoulBrood II for macOS: a Dock app around the local board.
   Opening it (or clicking it in the Dock) starts the board if needed and shows it in the browser.
   Quit (Dock menu, Cmd-Q) stops the board cleanly: HotFrass goes offline and the engines close.
   When the board is quit from its own Quit button, this app quits too. */
#import <Cocoa/Cocoa.h>
#include <mach-o/dyld.h>
#include <signal.h>

static NSString *resourcesDir(void) {
    char path[PATH_MAX], resolved[PATH_MAX]; uint32_t size = sizeof(path);
    if (_NSGetExecutablePath(path, &size) || !realpath(path, resolved)) return nil;
    NSString *exe = [NSString stringWithUTF8String:resolved];
    return [[[exe stringByDeletingLastPathComponent] stringByDeletingLastPathComponent] stringByAppendingPathComponent:@"Resources"];
}

@interface Board : NSObject <NSApplicationDelegate>
@property (copy) NSString *statePath;
@property BOOL quitting;
@end

@implementation Board
- (NSString *)python {
    NSString *bundled = [resourcesDir() stringByAppendingPathComponent:@"python/bin/python3"];
    return [[NSFileManager defaultManager] isExecutableFileAtPath:bundled] ? bundled : @"/usr/bin/python3";
}
- (NSString *)launcher:(NSArray *)extra wait:(BOOL)wait {
    NSTask *task = [NSTask new];
    task.executableURL = [NSURL fileURLWithPath:[self python]];
    task.arguments = [@[@"-E", @"-s", @"-B", [resourcesDir() stringByAppendingPathComponent:@"launcher.py"]] arrayByAddingObjectsFromArray:extra];
    if (!wait) {  // no pipe: the board it starts must not hold anything of ours open
        task.standardOutput = [NSFileHandle fileHandleWithNullDevice];
        task.standardError = [NSFileHandle fileHandleWithNullDevice];
        return [task launchAndReturnError:nil] ? @"" : nil;
    }
    NSPipe *out = [NSPipe pipe]; task.standardOutput = out;
    task.standardError = [NSFileHandle fileHandleWithNullDevice];
    if (![task launchAndReturnError:nil]) return nil;
    NSData *data = [[out fileHandleForReading] readDataToEndOfFile];
    [task waitUntilExit];
    return [[[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding] stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
}
- (BOOL)boardRunning {
    NSData *data = [NSData dataWithContentsOfFile:self.statePath];
    if (!data) return NO;
    NSDictionary *state = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
    pid_t pid = [state[@"pid"] intValue];
    return pid > 0 && kill(pid, 0) == 0;
}
- (void)applicationDidFinishLaunching:(NSNotification *)note {
    self.statePath = [self launcher:@[@"--state-path"] wait:YES];
    [self launcher:@[] wait:NO];  // start the board if needed and open it in the browser (never block the Dock)
    // When the board is quit from its own Quit button, follow it.
    __block int seen = 0;  // follow the board only once it has been seen running (it takes a few seconds to start)
    [NSTimer scheduledTimerWithTimeInterval:2 repeats:YES block:^(NSTimer *t) {
        BOOL up = self.statePath.length && [self boardRunning];
        if (up) seen = 1;
        else if (seen && !self.quitting) { self.quitting = YES; [NSApp terminate:nil]; }
    }];
}
- (BOOL)applicationShouldHandleReopen:(NSApplication *)app hasVisibleWindows:(BOOL)visible {
    [self launcher:@[] wait:NO];  // Dock click: show the board again (starting it if it stopped)
    return NO;
}
- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)app {
    if (!self.quitting) { self.quitting = YES; [self launcher:@[@"--quit"] wait:YES]; }
    return NSTerminateNow;
}
@end

int main(void) {
    @autoreleasepool {
        NSApplication *app = [NSApplication sharedApplication];
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        Board *board = [Board new];
        app.delegate = board;
        NSMenu *bar = [NSMenu new]; NSMenuItem *item = [NSMenuItem new]; [bar addItem:item];
        NSMenu *menu = [NSMenu new];
        [menu addItemWithTitle:@"Quit FoulBrood II" action:@selector(terminate:) keyEquivalent:@"q"];
        item.submenu = menu; app.mainMenu = bar;
        [app run];
    }
    return 0;
}
