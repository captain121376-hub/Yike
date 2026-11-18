"""AX compatibility without reading any real app or clipboard."""
import unittest
from unittest.mock import Mock, patch
import yike_selection as selection


class SelectionTests(unittest.TestCase):
    def test_native_range_and_marker_read_only_selected_text(self):
        for range_name, string_name in [('AXSelectedTextRange', 'AXStringForRange'),
                                        ('AXSelectedTextMarkerRange', 'AXStringForTextMarkerRange')]:
            values = {range_name: 'selected-range'}
            with patch.object(selection, 'attribute', side_effect=lambda e, n: values.get(n)), \
                 patch.object(selection.AX, 'AXUIElementCopyParameterizedAttributeValue', return_value=(0, '选中的文字')) as read:
                self.assertEqual(selection.read_selected_range('element'), '选中的文字')
                self.assertEqual(read.call_args.args[1], string_name)
                self.assertEqual(read.call_args.args[2], 'selected-range')

    def test_secure_field_cannot_fall_back_to_other_attributes(self):
        with patch.object(selection, 'attribute', return_value='AXSecureTextField'), \
             patch.object(selection.AX, 'AXUIElementCopyParameterizedAttributeValue') as read:
            with self.assertRaisesRegex(selection.SelectionUnavailable, '安全输入框'):
                selection.read_selected_range('password')
            read.assert_not_called()

    def test_editor_parent_is_checked_without_scanning_document(self):
        fake = Mock()
        fake.AXUIElementCreateApplication.return_value = 'app'
        fake.AXUIElementGetPid.return_value = (0, 123)
        fake.AXUIElementIsAttributeSettable.return_value = (0, False)
        attrs = {('app', 'AXFocusedUIElement'): 'inline', ('inline', 'AXParent'): 'editor'}
        with patch.object(selection, 'AX', fake), \
             patch.object(selection, 'attribute', side_effect=lambda e, n: attrs.get((e, n))), \
             patch.object(selection, 'read_selected_range', side_effect=lambda e: 'selected' if e == 'editor' else ''):
            self.assertEqual(selection.read_app_selection(123), 'selected')

    def test_app_accessibility_is_enabled_only_when_writable(self):
        fake = Mock()
        fake.AXUIElementIsAttributeSettable.side_effect = [(0, True), (-25205, False)]
        with patch.object(selection, 'AX', fake):
            selection.enable_app_accessibility('app')
        fake.AXUIElementSetAttributeValue.assert_called_once_with('app', 'AXManualAccessibility', True)

    def test_missing_selection_does_not_read_entire_value(self):
        with patch.object(selection, 'attribute', return_value=None) as attribute:
            self.assertEqual(selection.read_selected_range('empty'), '')
        self.assertNotIn('AXValue', [call.args[1] for call in attribute.call_args_list])

    def test_global_secure_input_allows_only_readonly_selected_content(self):
        for role, should_read in [('AXWebArea', True), ('AXStaticText', True), ('AXTextArea', True), ('AXTextField', False)]:
            fake = Mock()
            fake.AXUIElementCreateApplication.return_value = 'app'
            fake.AXUIElementIsAttributeSettable.return_value = (0, False)
            values = {('app', 'AXFocusedUIElement'): 'focused', ('focused', 'AXRole'): role}
            with patch.object(selection, 'AX', fake), \
                 patch.object(selection, 'attribute', side_effect=lambda e, n: values.get((e, n))), \
                 patch.object(selection, 'read_selected_range', return_value='selected reply') as read:
                if should_read:
                    self.assertEqual(selection.read_app_selection(123, secure_input=True), 'selected reply')
                else:
                    with self.assertRaises(selection.SelectionUnavailable):
                        selection.read_app_selection(123, secure_input=True)
                    read.assert_not_called()

    def test_pointer_selection_is_used_instead_of_focused_composer(self):
        fake = Mock()
        fake.AXUIElementCreateApplication.return_value = 'app'
        fake.AXUIElementIsAttributeSettable.return_value = (0, False)
        fake.AXUIElementCopyElementAtPosition.return_value = (0, 'reply')
        fake.AXUIElementGetPid.return_value = (0, 123)
        attrs = {('app', 'AXFocusedUIElement'): 'composer', ('reply', 'AXRole'): 'AXStaticText',
                 ('composer', 'AXRole'): 'AXTextField', ('reply', 'AXSelectedText'): 'selected reply'}
        with patch.object(selection, 'AX', fake), \
             patch.object(selection, 'attribute', side_effect=lambda e, n: attrs.get((e, n))):
            self.assertEqual(selection.read_app_selection(123, point=(100, 200), secure_input=True), 'selected reply')
        fake.AXUIElementCopyElementAtPosition.assert_called_once_with('app', 100., 200., None)
