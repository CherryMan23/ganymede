# python
from unittest      import TestCase
from unittest.mock import Mock, patch
# project
from ganymede.ui import GanymedeWindow, IGanymedeWindowDrawProcessor, WindowContext, WindowInfo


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
        glfw.get_window_content_scale.side_effect = [(1.25, 1.25), (0, 0), (1.75, 1.75)]
        glfw.swap_buffers.side_effect = events.swap
        imgui.new_frame.side_effect   = events.new_frame
        renderer.render.side_effect   = events.render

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
            ['draw', 'new_frame', 'widgets', 'render', 'swap'] * 2
        )
        expected = [WindowInfo(640, 240, -110, 300, 1.25), WindowInfo(800, 600, 20, 55, 1.75)]
        for idx, info in enumerate(expected):
            context = events.draw.call_args_list[idx].args[0]
            self.assertEqual(context.get_info(), info)
            self.assertIs(context, events.widgets.call_args_list[idx].args[0])

        glfw.wait_events_timeout.assert_called_once()
        renderer.shutdown.assert_called_once()
        imgui.destroy_context.assert_called_once()
        glfw.destroy_window.assert_called_once()
        glfw.terminate.assert_called_once()


    def test_draw_only_window_without_content_scale(self) -> None:
        glfw = Mock()
        del glfw.get_window_content_scale
        glfw.get_framebuffer_size.return_value = (320, 200)
        glfw.get_window_pos.return_value       = (10, 20)
        glfw.window_should_close.side_effect   = [False, True]

        class Processor(IGanymedeWindowDrawProcessor):
            def draw_process(self, context : WindowContext) -> None:
                self.info = context.get_info()

        processor = Processor()
        with patch.dict('sys.modules', {'imgui': None}), \
             patch('ganymede.ui.ganymede_window.glfw', glfw), \
             patch('ganymede.ui.ganymede_window.gl'), \
             patch('ganymede.ui.window_context.gl'):
            window = GanymedeWindow('draw only', processor)
            window.start()
            window.join()

        self.assertEqual(processor.info, WindowInfo(320, 200, 10, 20, None))
        self.assertIsNone(window.impl)
        glfw.swap_buffers.assert_called_once()
