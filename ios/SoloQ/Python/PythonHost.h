#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

/// Runs SoloQ's core (soloq/embedded.py) inside the app.
@interface PythonHost : NSObject

/// Starts Python, once. What went wrong, or nil.
+ (nullable NSString *)start;

/// Calls a function of soloq.embedded that takes bytes and returns bytes. Blocks, so never from the main thread.
+ (nullable NSData *)call:(NSString *)function with:(NSData *)message error:(NSError **)error;

@end

NS_ASSUME_NONNULL_END
