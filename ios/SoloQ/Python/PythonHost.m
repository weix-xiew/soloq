#import "PythonHost.h"
#import <Python/Python.h>

static PyObject *module;

/// The exception that has just been raised, as "Type: text". Needs the GIL.
static NSString *problem(void) {
    PyObject *raised = PyErr_GetRaisedException();
    if (!raised) return @"Unknown problem";
    PyObject *text = PyObject_Str(raised);
    const char *characters = text ? PyUnicode_AsUTF8(text) : NULL;
    NSString *result = [NSString stringWithFormat:@"%s: %@", Py_TYPE(raised)->tp_name, characters ? @(characters) : @""];
    PyErr_Clear();
    Py_XDECREF(text);
    Py_DECREF(raised);
    return result;
}

@implementation PythonHost

+ (nullable NSString *)start {
    static NSString *failure;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ failure = [self startInterpreter]; });
    return failure;
}

+ (nullable NSString *)startInterpreter {
    PyPreConfig before;
    PyPreConfig_InitIsolatedConfig(&before);
    before.utf8_mode = 1;
    PyStatus status = Py_PreInitialize(&before);
    if (PyStatus_Exception(status)) return @(status.err_msg ?: "Py_PreInitialize");

    PyConfig config;
    PyConfig_InitIsolatedConfig(&config);
    config.write_bytecode = 0; // the app's own files can't be changed
    config.buffered_stdio = 0;
    config.install_signal_handlers = 0;
    config.use_system_logger = 1;
    NSString *home = [NSBundle.mainBundle.resourcePath stringByAppendingPathComponent:@"python"];
    status = PyConfig_SetBytesString(&config, &config.home, home.fileSystemRepresentation);
    if (!PyStatus_Exception(status)) status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status)) return @(status.err_msg ?: "Py_InitializeFromConfig");

    module = PyImport_ImportModule("soloq.embedded");
    NSString *failure = module ? nil : problem();
    PyEval_SaveThread(); // from here on every call takes the GIL for itself
    return failure;
}

+ (nullable NSData *)call:(NSString *)function with:(NSData *)message error:(NSError **)error {
    NSString *failure = [self start];
    NSData *result = nil;
    if (!failure) {
        PyGILState_STATE state = PyGILState_Ensure();
        PyObject *answer = PyObject_CallMethod(module, function.UTF8String, "y#", (const char *)message.bytes ?: "", (Py_ssize_t)message.length);
        char *bytes;
        Py_ssize_t length;
        if (answer && PyBytes_AsStringAndSize(answer, &bytes, &length) == 0) {
            result = [NSData dataWithBytes:bytes length:(NSUInteger)length];
        } else {
            failure = problem();
        }
        Py_XDECREF(answer);
        PyGILState_Release(state);
    }
    if (!result && error) *error = [NSError errorWithDomain:@"SoloQ.Python" code:1 userInfo:@{NSLocalizedDescriptionKey: failure ?: @""}];
    return result;
}

@end
