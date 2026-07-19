# # -*- coding: utf-8 -*-
# # Python 2.1 compatible BGM hardware audio diagnostic script.
# True = 1
# False = 0
#
# import psp2d
# import pspmp3
#
#
# def log_error(msg):
#     """Writes results locally to the same directory as the script."""
#     try:
#         f = open("bgm_debug_log.txt", "a")
#         f.write(msg + "\n")
#         f.close()
#     except:
#         pass
#
#
# def main():
#     screen = psp2d.Screen()
#     try:
#         font = psp2d.Font("font.png")
#     except:
#         font = None
#
#
#
#     log_error("--- New Local BGM Test Execution ---")
#
#     # 1. Initialize Engine (Testing the required 1-argument signature)
#     init_status = "OK"
#     try:
#         # Try channel 1 first (standard for audio thread allocation)
#         pspmp3.init(1)
#         init_status = "OK (Channel 1)"
#     except Exception, e:
#         try:
#             # Fallback to channel 0 if 1 fails
#             pspmp3.init(0)
#             init_status = "OK (Channel 0)"
#         except Exception, e2:
#             init_status = "Init Fail: " + str(e2)
#             log_error("Init failed with 1 and 0: " + str(e2))
#
#     # 2. Load Local File (Should succeed once Init passes)
#     load_status = "OK"
#     try:
#         pspmp3.load("bgm.mp3")
#     except Exception, e:
#         load_status = "Load Fail: " + str(e)
#         log_error(load_status)
#
#     err_line1 = "None"
#     err_line2 = "None"
#     last_test = "None"
#
#     was_cross = False
#     was_circle = False
#
#     while True:
#         pad = psp2d.Controller()
#         screen.clear(psp2d.Color(20, 30, 50))
#
#         if font:
#             font.drawText(screen, 15, 10, "--- HARDWARE BGM SIGNATURE TEST ---")
#             font.drawText(screen, 15, 35, "Engine Init: " + init_status)
#             font.drawText(screen, 15, 55, "File Load:   " + load_status)
#
#             font.drawText(screen, 15, 95, "TEST CONTROLS:")
#             font.drawText(screen, 30, 125, "CROSS (X) -> play()")
#             font.drawText(screen, 30, 155, "CIRCLE (O) -> stop()")
#
#             font.drawText(screen, 15, 195, "Last Run: " + last_test)
#             font.drawText(screen, 15, 220, "Error L1: " + err_line1)
#             font.drawText(screen, 15, 240, "Error L2: " + err_line2)
#
#         def capture_exception(test_name, ex):
#             full_str = "[" + test_name + "] " + str(ex)
#             log_error(full_str)
#             if len(full_str) > 42:
#                 return full_str[0:42], full_str[42:84]
#             else:
#                 return full_str, "None"
#
#         # Test: No-arguments play()
#         if pad.cross and not was_cross:
#             last_test = "play()"
#             try:
#                 pspmp3.play()
#                 err_line1, err_line2 = "Success! Playing track.", "None"
#             except Exception, e:
#                 err_line1, err_line2 = capture_exception(last_test, e)
#             was_cross = True
#         elif not pad.cross:
#             was_cross = False
#
#         # Test: Stop
#         if pad.circle and not was_circle:
#             last_test = "stop()"
#             try:
#                 pspmp3.stop()
#                 err_line1, err_line2 = "Engine stopped.", "None"
#             except Exception, e:
#                 err_line1, err_line2 = capture_exception(last_test, e)
#             was_circle = True
#         elif not pad.circle:
#             was_circle = False
#
#         screen.swap()
#
#
# if __name__ == "__main__":
#     main()

