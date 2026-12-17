#import <ServiceManagement/ServiceManagement.h>

// SMAppService tells us what's registered, even after bootout. Only the older API tells us
// what's loaded, with its arguments, without starting launchctl on every poll.
static inline NSDictionary *sideboxJob(NSString *label) {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
    return CFBridgingRelease(SMJobCopyDictionary(kSMDomainUserLaunchd, (__bridge CFStringRef)label));
#pragma clang diagnostic pop
}
