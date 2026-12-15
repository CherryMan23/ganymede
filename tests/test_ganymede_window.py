# python
from typing        import List
from unittest      import TestCase
from unittest.mock import Mock, call, patch
# 3rd party
import glfw as glfw_api
# project
from ganymede.ui import (
    GanymedeWindow, IGanymedeWindowDrawProcessor, WindowContext, WindowInfo, WindowMode,
    InputActionType, InputEvent, KeyboardEvent, KeyboardKey, MouseButton, MouseEvent, MouseScrollEvent
)


class GanymedeWindowTest(TestCase):
    def test_frame_order_and_window_updates(self) -> None:
        events   = Mock()
        glfw     = Mock()
        imgui    = Mock()
        backend  = Mock()
        renderer = backend.GlfwRenderer.return_value

        class Processor(IGanymedeWindowDrawProcessor):
            def draw_process(self, context : WindowContext) -> None:
                events.draw(context)


            def imgui_process(self, context : WindowContext) -> None:
                events.widgets(context)

        glfw.window_should_close.side_effect  = [False, False, False, True]
        glfw.get_framebuffer_size.side_effect = [(640, 240), (0, 0), (800, 600)]
        glfw.get_window_pos.side_effect       = [(-110, 300), (0, 0), (20, 55)]
        glfw.get_cursor_pos.side_effect       = [(30.5, 60.25), (-10.5, 625.0)]
        glfw.get_window_attrib.side_effect    = [glfw_api.TRUE, glfw_api.FALSE]
        glfw.get_window_content_scale.side_effect = [(1.25, 1.25), (0, 0), (1.75, 1.75)]
        glfw.swap_buffers.side_effect       = events.swap
        renderer.process_inputs.side_effect = events.inputs
        imgui.new_frame.side_effect         = events.new_frame
        renderer.render.side_effect         = events.render

        with patch.dict('sys.modules', {'imgui': imgui, 'imgui.integrations.glfw': backend}), \
             patch('ganymede.ui.ganymede_window.glfw', glfw), \
             patch('ganymede.ui.ganymede_window.gl'), \
             patch('ganymede.ui.window_context.gl'):
            window = GanymedeWindow('frames', Processor())
            window.start()
            window.join()

        self.assertTrue(window.is_stopped())
        self.assertEqual(
            [event[0] for event in events.mock_calls],
            ['inputs', 'new_frame', 'draw', 'widgets', 'render', 'swap'] * 2
        )
        expected = [WindowInfo(640, 240, -110, 300, 1.25), WindowInfo(800, 600, 20, 55, 1.75)]
        positions = [(30.5, 60.25), (-10.5, 625.0)]
        for idx, info in enumerate(expected):
            context = events.draw.call_args_list[idx].args[0]
            self.assertEqual(context.get_info(), info)
            self.assertEqual(context.get_cursor_position(), positions[idx])
            self.assertIs(context.is_cursor_inside(), idx == 0)
            self.assertIs(context, events.widgets.call_args_list[idx].args[0])

        self.assertEqual(glfw.get_window_attrib.call_args_list, [call(window.window, glfw.HOVERED)] * 2)
        glfw.wait_events_timeout.assert_called_once()
        renderer.shutdown.assert_called_once()
        imgui.destroy_context.assert_called_once()
        glfw.destroy_window.assert_called_once()
        glfw.terminate.assert_called_once()


    def test_borderless_windowed_round_trip(self) -> None:
        glfw    = Mock()
        imgui   = Mock()
        backend = Mock()
        handle  = glfw.create_window.return_value
        modes   = []
        widgets = []

        class Processor(IGanymedeWindowDrawProcessor):
            def draw_process(self, context : WindowContext) -> None:
                modes.append(context.get_current_window_mode())
                if len(modes) <= 2:
                    context.set_borderless_windowed()


            def imgui_process(self, context : WindowContext) -> None:
                widgets.append(context.get_current_window_mode())
                if len(widgets) >= 3:
                    context.set_windowed()

        glfw.window_should_close.side_effect       = [False, False, False, False, True]
        glfw.get_window_pos.return_value           = (-520, 60)
        glfw.get_window_size.return_value          = (800, 450)
        glfw.get_framebuffer_size.return_value     = (1600, 900)
        glfw.get_window_content_scale.return_value = (2.0, 2.0)
        glfw.get_window_attrib.side_effect         = lambda window, attr: attr == glfw.DECORATED
        glfw.get_monitors.return_value             = ['primary', 'left']
        glfw.get_monitor_pos.side_effect           = [(0, 0), (-1280, -100)]
        glfw.get_video_mode.side_effect            = [Mock(size=(1920, 1080)), Mock(size=(1280, 1024))]

        with patch.dict('sys.modules', {'imgui': imgui, 'imgui.integrations.glfw': backend}), \
             patch('ganymede.ui.ganymede_window.glfw', glfw), \
             patch('ganymede.ui.ganymede_window.gl'), \
             patch('ganymede.ui.window_context.gl'):
            window = GanymedeWindow('window modes', Processor())
            window.start()
            window.join()

        borderless = WindowMode.BORDERLESS_WINDOWED
        self.assertEqual(modes, [WindowMode.WINDOW, borderless, borderless, WindowMode.WINDOW])
        self.assertEqual(widgets, [borderless, borderless, borderless, WindowMode.WINDOW])
        self.assertEqual(glfw.set_window_attrib.call_args_list, [
            call(handle, glfw.DECORATED, glfw.FALSE),
            call(handle, glfw.DECORATED, True)
        ])
        self.assertEqual(glfw.set_window_monitor.call_args_list, [
            call(handle, None, -1280, -100, 1280, 1024, glfw.DONT_CARE),
            call(handle, None, -520, 60, 800, 450, glfw.DONT_CARE)
        ])
        glfw.restore_window.assert_not_called()
        glfw.maximize_window.assert_not_called()


    def test_restore_maximized_window_without_imgui(self) -> None:
        glfw   = Mock()
        handle = glfw.create_window.return_value
        modes  = []

        class Processor(IGanymedeWindowDrawProcessor):
            def draw_process(self, context : WindowContext) -> None:
                modes.append(context.get_current_window_mode())
                if len(modes) == 1:
                    context.set_borderless_windowed()
                else:
                    context.set_windowed()

        def restore_window(window) -> None:
            glfw.get_window_pos.return_value  = (100, 200)
            glfw.get_window_size.return_value = (640, 360)

        glfw.window_should_close.side_effect       = [False, False, True]
        glfw.get_window_pos.return_value           = (0, 30)
        glfw.get_window_size.return_value          = (1920, 1000)
        glfw.get_framebuffer_size.return_value     = (1920, 1000)
        glfw.get_window_content_scale.return_value = (1.0, 1.0)
        glfw.get_window_attrib.return_value        = glfw_api.TRUE
        glfw.get_monitors.return_value             = ['primary']
        glfw.get_monitor_pos.return_value          = (0, 0)
        glfw.get_video_mode.return_value           = Mock(size=(1920, 1080))
        glfw.restore_window.side_effect            = restore_window

        with patch.dict('sys.modules', {'imgui': None}), \
             patch('ganymede.ui.ganymede_window.glfw', glfw), \
             patch('ganymede.ui.ganymede_window.gl'), \
             patch('ganymede.ui.window_context.gl'):
            window = GanymedeWindow('maximized', Processor())
            window.start()
            window.join()

        self.assertEqual(modes, [WindowMode.WINDOW, WindowMode.BORDERLESS_WINDOWED])
        glfw.restore_window.assert_called_once_with(handle)
        glfw.set_window_monitor.assert_called_with(handle, None, 100, 200, 640, 360, glfw.DONT_CARE)
        glfw.maximize_window.assert_called_once_with(handle)


    def __run_input_frames(self, glfw : Mock, imgui : Mock, backend : Mock) -> List[List[InputEvent]]:
        draw_events   = []
        widget_events = []

        class Processor(IGanymedeWindowDrawProcessor):
            def draw_process(self, context : WindowContext) -> None:
                draw_events.append(context.get_input_events())
                context.get_input_events().clear()


            def imgui_process(self, context : WindowContext) -> None:
                widget_events.append(context.get_input_events())

        renderer = backend.GlfwRenderer.return_value
        glfw.set_key_callback.return_value          = renderer.keyboard_callback
        glfw.set_mouse_button_callback.return_value = None
        glfw.set_scroll_callback.return_value       = renderer.scroll_callback
        glfw.get_window_attrib.return_value         = glfw_api.TRUE
        glfw.get_window_pos.return_value            = (0, 0)
        glfw.get_window_content_scale.return_value  = (1.0, 1.0)

        with patch.dict('sys.modules', {'imgui': imgui, 'imgui.integrations.glfw': backend}), \
             patch('ganymede.ui.ganymede_window.glfw', glfw), \
             patch('ganymede.ui.ganymede_window.gl'), \
             patch('ganymede.ui.window_context.gl'):
            window = GanymedeWindow('input', Processor())
            window.start()
            window.join()

        self.assertEqual(widget_events, draw_events)
        return draw_events


    def test_input_events_between_frames(self) -> None:
        glfw     = Mock()
        imgui    = Mock()
        backend  = Mock()
        renderer = backend.GlfwRenderer.return_value
        handle   = glfw.create_window.return_value

        imgui.get_io.return_value.want_capture_mouse    = False
        imgui.get_io.return_value.want_capture_keyboard = False

        def poll_events() -> None:
            if glfw.poll_events.call_count == 1:
                on_key = glfw.set_key_callback.call_args.args[1]
                on_key(handle, glfw_api.KEY_ENTER, 28, glfw_api.PRESS, glfw_api.MOD_SHIFT)

        def wait_events(timeout : float) -> None:
            on_key    = glfw.set_key_callback.call_args.args[1]
            on_button = glfw.set_mouse_button_callback.call_args.args[1]
            on_scroll = glfw.set_scroll_callback.call_args.args[1]
            on_button(handle, glfw_api.MOUSE_BUTTON_LEFT, glfw_api.PRESS, glfw_api.MOD_SHIFT)
            on_scroll(handle, -0.25, 1.5)
            on_key(handle, glfw_api.KEY_ENTER, 28, glfw_api.REPEAT, glfw_api.MOD_SHIFT)
            on_scroll(handle, 0.0, -0.5)
            on_button(handle, glfw_api.MOUSE_BUTTON_LEFT, glfw_api.RELEASE, 0)
            on_key(handle, glfw_api.KEY_ENTER, 28, glfw_api.RELEASE, 0)

        glfw.poll_events.side_effect          = poll_events
        glfw.wait_events_timeout.side_effect  = wait_events
        glfw.window_should_close.side_effect  = [False, False, False, True]
        glfw.get_framebuffer_size.side_effect = [(0, 0), (640, 240), (640, 240)]
        glfw.get_cursor_pos.side_effect       = [
            (10.5, 20.0), (11.0, 21.5), (12.5, 23.0), (15.0, 25.0),
            (20.0, 30.0), (25.0, 35.0)
        ]

        draw_events = self.__run_input_frames(glfw, imgui, backend)
        expected = [
            KeyboardEvent(KeyboardKey.ENTER, InputActionType.PRESSS, 28, glfw_api.MOD_SHIFT),
            MouseEvent(MouseButton.LEFT, InputActionType.PRESS, (10.5, 20.0), glfw_api.MOD_SHIFT),
            MouseScrollEvent(-0.25, 1.5, (11.0, 21.5)),
            KeyboardEvent(KeyboardKey.ENTER, InputActionType.REPEATER, 28, glfw_api.MOD_SHIFT),
            MouseScrollEvent(0.0, -0.5, (12.5, 23.0)),
            MouseEvent(MouseButton.LEFT, InputActionType.RELEASE, (15.0, 25.0)),
            KeyboardEvent(KeyboardKey.ENTER, InputActionType.RELEASE, 28)
        ]
        self.assertEqual(draw_events, [expected, []])
        self.assertEqual(renderer.keyboard_callback.call_args_list, [
            call(handle, glfw_api.KEY_ENTER, 28, glfw_api.PRESS, glfw_api.MOD_SHIFT),
            call(handle, glfw_api.KEY_ENTER, 28, glfw_api.REPEAT, glfw_api.MOD_SHIFT),
            call(handle, glfw_api.KEY_ENTER, 28, glfw_api.RELEASE, 0)
        ])
        self.assertEqual(renderer.scroll_callback.call_args_list, [
            call(handle, -0.25, 1.5),
            call(handle, 0.0, -0.5)
        ])


    def test_imgui_input_capture(self) -> None:
        glfw     = Mock()
        imgui    = Mock()
        backend  = Mock()
        renderer = backend.GlfwRenderer.return_value
        io       = imgui.get_io.return_value
        handle   = glfw.create_window.return_value

        captures = iter([(True, False), (False, True), (True, True), (False, False)])

        def new_frame() -> None:
            io.want_capture_mouse, io.want_capture_keyboard = next(captures)

        def poll_events() -> None:
            on_key    = glfw.set_key_callback.call_args.args[1]
            on_button = glfw.set_mouse_button_callback.call_args.args[1]
            on_scroll = glfw.set_scroll_callback.call_args.args[1]
            frame     = glfw.poll_events.call_count
            if frame == 1:
                on_button(handle, glfw_api.MOUSE_BUTTON_LEFT, glfw_api.PRESS, 0)
                on_scroll(handle, 0.0, 1.0)
                on_key(handle, glfw_api.KEY_A, 30, glfw_api.PRESS, 0)
            elif frame == 2:
                on_button(handle, glfw_api.MOUSE_BUTTON_LEFT, glfw_api.RELEASE, 0)
                on_key(handle, glfw_api.KEY_A, 30, glfw_api.REPEAT, 0)
                on_key(handle, glfw_api.KEY_A, 30, glfw_api.RELEASE, 0)
                on_scroll(handle, 0.5, -1.0)
                on_button(handle, glfw_api.MOUSE_BUTTON_RIGHT, glfw_api.PRESS, 0)
                on_key(handle, glfw_api.KEY_ENTER, 28, glfw_api.PRESS, 0)
            elif frame == 3:
                on_button(handle, glfw_api.MOUSE_BUTTON_RIGHT, glfw_api.RELEASE, 0)
                on_scroll(handle, 1.0, 0.0)
                on_key(handle, glfw_api.KEY_ENTER, 28, glfw_api.REPEAT, 0)
            else:
                on_key(handle, glfw_api.KEY_ENTER, 28, glfw_api.REPEAT, 0)
                on_key(handle, glfw_api.KEY_ENTER, 28, glfw_api.RELEASE, 0)
                on_key(handle, glfw_api.KEY_ENTER, 28, glfw_api.PRESS, 0)

        imgui.new_frame.side_effect            = new_frame
        glfw.poll_events.side_effect           = poll_events
        glfw.window_should_close.side_effect   = [False, False, False, False, True]
        glfw.get_framebuffer_size.return_value = (640, 240)
        glfw.get_cursor_pos.return_value       = (20.0, 30.0)

        draw_events = self.__run_input_frames(glfw, imgui, backend)
        self.assertEqual(draw_events, [
            [KeyboardEvent(KeyboardKey.A, InputActionType.PRESS, 30)],
            [
                KeyboardEvent(KeyboardKey.A, InputActionType.RELEASE, 30),
                MouseScrollEvent(0.5, -1.0, (20.0, 30.0)),
                MouseEvent(MouseButton.RIGHT, InputActionType.PRESS, (20.0, 30.0))
            ],
            [MouseEvent(MouseButton.RIGHT, InputActionType.RELEASE, (20.0, 30.0))],
            [KeyboardEvent(KeyboardKey.ENTER, InputActionType.PRESS, 28)]
        ])
        self.assertEqual(renderer.keyboard_callback.call_count, 8)
        self.assertEqual(renderer.scroll_callback.call_count, 3)


    def test_draw_only_window_without_content_scale(self) -> None:
        glfw = Mock()
        del glfw.get_window_content_scale

        def poll_events() -> None:
            handle, on_key = glfw.set_key_callback.call_args.args
            on_scroll      = glfw.set_scroll_callback.call_args.args[1]
            on_key(handle, glfw_api.KEY_UNKNOWN, 123, glfw_api.PRESS, 0)
            on_scroll(handle, 0.75, 0.0)

        glfw.set_key_callback.return_value     = None
        glfw.set_scroll_callback.return_value  = None
        glfw.get_cursor_pos.side_effect        = [(40.0, 70.5), (50.5, 80.0)]
        glfw.get_window_attrib.return_value    = glfw_api.FALSE
        glfw.poll_events.side_effect           = poll_events
        glfw.get_framebuffer_size.return_value = (320, 200)
        glfw.get_window_pos.return_value       = (10, 20)
        glfw.window_should_close.side_effect   = [False, True]

        class Processor(IGanymedeWindowDrawProcessor):
            def draw_process(self, context : WindowContext) -> None:
                self.info     = context.get_info()
                self.events   = context.get_input_events()
                self.position = context.get_cursor_position()
                self.inside   = context.is_cursor_inside()

        processor = Processor()
        with patch.dict('sys.modules', {'imgui': None}), \
             patch('ganymede.ui.ganymede_window.glfw', glfw), \
             patch('ganymede.ui.ganymede_window.gl'), \
             patch('ganymede.ui.window_context.gl'):
            window = GanymedeWindow('draw only', processor)
            window.start()
            window.join()

        self.assertEqual(processor.info, WindowInfo(320, 200, 10, 20, None))
        self.assertEqual(processor.position, (50.5, 80.0))
        self.assertIs(processor.inside, False)
        self.assertEqual(processor.events, [
            KeyboardEvent(KeyboardKey.UNKNOWN, InputActionType.PRESS, 123),
            MouseScrollEvent(0.75, 0.0, (40.0, 70.5))
        ])
        self.assertIsNone(window.impl)
        glfw.swap_buffers.assert_called_once()
