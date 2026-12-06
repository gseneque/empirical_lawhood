/* SPDX-License-Identifier: MPL-2.0
 * Initialize Xlib locking before ezQuake/SDL opens its first display. Mesa
 * can create rendering threads while SDL is negotiating a GL context.
 */
#include <X11/Xlib.h>
#include <unistd.h>

__attribute__((constructor)) static void initialize_x11_threads(void)
{
    if (!XInitThreads()) {
        static const char message[] = "EL ezQuake: Xlib thread initialization failed\n";
        (void)write(STDERR_FILENO, message, sizeof(message)-1);
        _exit(72);
    }
}
