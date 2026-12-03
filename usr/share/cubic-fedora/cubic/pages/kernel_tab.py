#!/usr/bin/python3

########################################################################
#                                                                      #
# kernel_tab.py                                                        #
#                                                                      #
# Copyright (C) 2020 PJ Singh <psingh.cubic@gmail.com>                 #
#                                                                      #
########################################################################

########################################################################
#                                                                      #
# This file is part of Cubic - Custom Ubuntu ISO Creator.              #
#                                                                      #
# Cubic is free software: you can redistribute it and/or modify        #
# it under the terms of the GNU General Public License as published by #
# the Free Software Foundation, either version 3 of the License, or    #
# (at your option) any later version.                                  #
#                                                                      #
# Cubic is distributed in the hope that it will be useful,             #
# but WITHOUT ANY WARRANTY; without even the implied warranty of       #
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the         #
# GNU General Public License for more details.                         #
#                                                                      #
# You should have received a copy of the GNU General Public License    #
# along with Cubic. If not, see <http://www.gnu.org/licenses/>.        #
#                                                                      #
########################################################################

########################################################################
# References
########################################################################

# N/A

########################################################################
# Imports
########################################################################

import gi
import os

gi.require_version('Gtk', '3.0')

from gi.repository import Gtk

from cubic.utilities import displayer
from cubic.utilities import i18n
from cubic.utilities import logger
from cubic.utilities import model

########################################################################
# Global Variables & Constants
########################################################################

# N/A

########################################################################
# Kernel Tab Class
########################################################################


class KernelTab():

    def __init__(self):
        """
        Create a new KernelTab.
        This method must be invoked using GLib.idle_add().
        """

        logger.log_label('Initialize Kernel Tab')

        # Load the user interface and immediately connect the signals to
        # the handlers.

        file_path = os.path.join(model.application.directory, 'cubic', 'pages', 'kernel_tab.ui')
        model.builder.add_from_file(file_path)
        model.builder.connect_signals({
            'on_toggled__kernel_tab__kernels_radio_button': self.on_toggled__kernel_tab__kernels_radio_button,
            'on_changed__kernel_tab__source_combo_box': self.on_changed__kernel_tab__source_combo_box,
            'on_clicked__kernel_tab__refresh_button': self.on_clicked__kernel_tab__refresh_button,
        })

        # The kernel source ("iso" or "chroot") determines which list is
        # shown and which files are copied when the disk is generated.
        self.source = model.kernel_source if model.kernel_source in ('iso', 'chroot') else 'iso'
        self.selected_kernel_indices = dict(model.selected_kernel_indices or {})
        self.selected_kernel_index = model.selected_kernel_index or 0
        self._updating_source = False

        combo_box = model.builder.get_object('kernel_tab__source_combo_box')
        if combo_box:
            self._updating_source = True
            combo_box.set_active(0 if self.source == 'iso' else 1)
            self._updating_source = False

        # REFERENCE: https://whyareyoureadingthisurl.wordpress.com/2012/01/21/howto-pack-gtk-cellrenderers-vertically-in-a-gtk-treeview/
        column = model.builder.get_object('kernel_tab__tree_view_column_2')
        area = column.get_area()
        area.set_orientation(Gtk.Orientation.VERTICAL)

    def create_linux_kernels_list(self, source=None):
        """
        Add kernels of the selected source (ISO or chroot) to the list
        store. Each source keeps its own selection, so switching between
        sources is non-destructive.
        """

        # Save the selection of the source that was displayed before
        # switching to a new source.
        if getattr(self, 'selected_kernel_index', None) is not None and getattr(self, 'source', None) in ('iso', 'chroot'):
            self.selected_kernel_indices[self.source] = self.selected_kernel_index

        if source in ('iso', 'chroot'):
            self.source = source

        if self.source == 'iso':
            kernel_details_list_from_model = model.iso_kernel_details_list
        else:
            kernel_details_list_from_model = model.chroot_kernel_details_list

        # Backwards compatibility: older projects may only have the
        # combined kernel_details_list.
        if not kernel_details_list_from_model:
            kernel_details_list_from_model = model.kernel_details_list or []

        model.kernel_details_list = kernel_details_list_from_model

        # The kernel tab list store columns are:
        # 0: version_name, 1: vmlinuz_file_name, 2: new_vmlinuz_file_name,
        # 3: initrd_file_name, 4: new_initrd_file_name, 5: directory,
        # 6: note, 7: is_selected, 8: source.
        kernel_details_list = []
        selected_index = 0
        for index, kernel_details in enumerate(kernel_details_list_from_model):
            is_selected = bool(kernel_details.get('is_selected'))
            if is_selected:
                selected_index = index
            kernel_details_list.append([
                kernel_details['version_name'],
                kernel_details['vmlinuz_file_name'],
                kernel_details['new_vmlinuz_file_name'],
                kernel_details['initrd_file_name'],
                kernel_details['new_initrd_file_name'],
                kernel_details['directory'],
                kernel_details['note'],
                is_selected,
                kernel_details.get('source', self.source),
            ])

        # Restore the selection remembered for this source (if any).
        remembered_index = self.selected_kernel_indices.get(self.source)
        if remembered_index is not None and 0 <= remembered_index < len(kernel_details_list):
            selected_index = remembered_index
        if kernel_details_list:
            for index, kernel_details in enumerate(kernel_details_list):
                kernel_details[7] = (index == selected_index)
            self.selected_kernel_index = selected_index
        else:
            self.selected_kernel_index = 0

        displayer.update_list_store('kernel_tab__list_store', kernel_details_list)

        source_text = i18n.tr('ISO kernel (original disk)') if self.source == 'iso' else i18n.tr('Chroot kernel (custom root /boot)')
        status_label = model.builder.get_object('kernel_tab__source_status_label')
        if status_label:
            status_label.set_label(f'{i18n.tr("Source")}: {source_text} ({len(kernel_details_list)})')

    ####################################################################
    # Handlers
    ####################################################################

    def on_toggled__kernel_tab__kernels_radio_button(self, widget, row):
        """
        Toggle the unselected and selected kernel check boxes. The
        list_store ('kernel_tab__list_store') is used by the Generate
        page to identify the selected kernel, so
        model.kernel_details_list does not need to be updated when the
        selected kernel changes.
        """

        logger.log_label('Selected kernel')

        list_store = model.builder.get_object('kernel_tab__list_store')

        # Unselect the previous kernel.
        list_store[self.selected_kernel_index][7] = False
        logger.log_value('The index of the previous selected kernel is', self.selected_kernel_index)

        # Save the index of the new selected kernel.
        self.selected_kernel_index = int(row)

        # Select the new kernel and update the selected kernel index.
        logger.log_value('The index of the selected kernel is', self.selected_kernel_index)
        list_store[self.selected_kernel_index][7] = True
        self.selected_kernel_indices[self.source] = self.selected_kernel_index

    def on_changed__kernel_tab__source_combo_box(self, widget):
        """
        Switch between the ISO kernel list and the chroot kernel list.
        """

        if getattr(self, '_updating_source', False):
            return
        source = 'iso' if widget.get_active() == 0 else 'chroot'
        if source == self.source:
            return

        logger.log_value('The kernel source is', source)
        self.create_linux_kernels_list(source)

    def on_clicked__kernel_tab__refresh_button(self, widget):
        """
        Rescan the ISO and chroot kernel directories. This is useful
        after installing a new kernel in the chroot terminal.
        """

        logger.log_label('Refresh kernel lists')
        # Import here to avoid a circular import at module load time.
        from cubic.pages import prepare_page
        model.iso_kernel_details_list, model.chroot_kernel_details_list = prepare_page.create_kernel_details_lists_by_source()
        self.create_linux_kernels_list()
