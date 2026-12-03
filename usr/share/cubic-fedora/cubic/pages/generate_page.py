#!/usr/bin/python3

########################################################################
#                                                                      #
# generate_page.py                                                     #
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

# http://manpages.ubuntu.com/manpages/groovy/man1/xorrisofs.1.html
# https://linux.die.net/man/8/mkisofs

########################################################################
# Imports
########################################################################

import bz2
import getpass
import gzip
import locale
import lzma
import os
import posixpath
import re
import shutil
import subprocess
import sys
import time

from cubic.constants import BOLD_RED, NORMAL
from cubic.constants import FIFTY_PERCENT
from cubic.constants import FINAL_PERCENT
from cubic.constants import GAP
from cubic.constants import MIB, GIB, MAXIMUM_DISK_SIZE_BYTES, MAXIMUM_DISK_SIZE_GIB
from cubic.constants import OK, ERROR, OPTIONAL, BULLET, PROCESSING, BLANK
from cubic.constants import SLEEP_0500_MS
from cubic.constants import TIME_STAMP_FORMAT_YYYYMMDD
from cubic.navigator import InterruptException
from cubic.pages import options_page
from cubic.utilities import constructor
from cubic.utilities import displayer
from cubic.utilities import file_utilities
from cubic.utilities import iso_utilities
from cubic.utilities import logger
from cubic.utilities import model
from cubic.utilities.processor import execute_synchronous
from cubic.utilities.progressor import track_progress

########################################################################
# Global Variables & Constants
########################################################################

name = 'generate_page'

########################################################################
# Navigation Functions
########################################################################


def setup(action, old_page=None):
    """
    Prepare this page for display. This function is executed while the
    previous page is still shown.

    Args:
    action : str
        The action from the previous page.
    old_page : str
        The previous page; optional.

    Returns:
    : None
        To continue to this page.
    error : str
        To automatically transition to an error page.
    """

    if action == 'generate':

        displayer.update_status('generate_page__copy_boot_files', BULLET)
        displayer.update_progress_bar_percent('generate_page__copy_boot_files_progress_bar', 0)
        # displayer.update_progress_bar_text('generate_page__copy_boot_files_progress_bar', ' ')
        displayer.update_label('generate_page__copy_boot_files_message', '...', False)

        displayer.update_status('generate_page__create_squashfs', BULLET)
        displayer.update_progress_bar_percent('generate_page__create_squashfs_progress_bar', 0)
        displayer.update_progress_bar_text('generate_page__create_squashfs_progress_bar', ' ')
        displayer.update_label('generate_page__create_squashfs_message', '...', False)

        displayer.update_status('generate_page__update_file_system_size', BULLET)
        displayer.update_label('generate_page__update_file_system_size_message', '...', False)

        displayer.update_status('generate_page__update_disk_and_installer_info', BULLET)
        displayer.update_label('generate_page__update_disk_and_installer_info_message', '...', False)

        displayer.update_status('generate_page__update_checksums', BULLET)
        displayer.update_progress_bar_percent('generate_page__update_checksums_progress_bar', 0)
        displayer.update_progress_bar_text('generate_page__update_checksums_progress_bar', ' ')
        displayer.update_label('generate_page__update_checksums_message', '...', False)

        displayer.update_status('generate_page__check_custom_disk_size', BULLET)
        displayer.update_label('generate_page__check_custom_disk_size_message', '...', False)

        displayer.update_status('generate_page__create_iso_image', BULLET)
        displayer.update_progress_bar_percent('generate_page__create_iso_image_progress_bar', 0)
        displayer.update_progress_bar_text('generate_page__create_iso_image_progress_bar', ' ')
        displayer.update_label('generate_page__create_iso_image_message', '...', False)

        displayer.update_status('generate_page__calculate_iso_image_checksum', BULLET)
        displayer.update_label('generate_page__calculate_iso_image_checksum_message', '...', False)

        displayer.reset_buttons(
            back_button_label='❬Back',
            back_action='back',
            back_button_style=None,
            is_back_sensitive=True,
            is_back_visible=True,
            next_button_label='Finish❭',
            next_action='finish',
            next_button_style=None,
            is_next_sensitive=False,
            is_next_visible=True)

        return

    else:

        logger.log_value('Error', f'{BOLD_RED}Unknown action for setup{NORMAL}')

        return 'unknown'


def enter(action, old_page=None):
    """
    Preform functions on this page after it is shown. This function is
    executed after the previous page is hidden.

    Args:
    action : str
        The action from the previous page.
    old_page : str
        The previous page; optional.

    Returns:
    : None
        To stay on this page.
    action : str
        To automatically transition to another page.
    error : str
        To automatically transition to an error page.
    """

    if action == 'generate':

        # --------------------------------------------------------------
        # Copy boot files
        # --------------------------------------------------------------

        # In fast mode the boot files of a previous Generate run are
        # normally reused. For disks that boot through a live root
        # (root=live:...), this would silently ignore the kernel selected
        # on the Kernel tab, so the selected kernel/initramfs are still
        # copied into the loader paths. The squashfs image itself is
        # still reused (see below), and a warning is logged because its
        # /usr/lib/modules tree will keep the modules of the original
        # kernel.
        if model.options.reuse_squashfs_image and not _disk_uses_dracut_live_root():
            logger.log_value('Skip. The boot files are reused', 'Reuse squashfs image')
            displayer.update_status('generate_page__copy_boot_files', OK)
            displayer.update_label('generate_page__copy_boot_files_message', 'Skipped. The existing boot files are reused.', False)
            time.sleep(SLEEP_0500_MS)
        else:
            if model.options.reuse_squashfs_image:
                logger.log_value('Warning', 'Fast mode reuses the compressed file system; the selected kernel is copied to the boot loader paths, but the live root still contains the modules of the previous kernel. Run a normal Generate to rebuild the compressed file system.')
            displayer.update_status('generate_page__copy_boot_files', PROCESSING)
            time.sleep(SLEEP_0500_MS)
            is_error = copy_kernel_files()
            if is_error: return  # Stay on this page.
            time.sleep(SLEEP_0500_MS)

        # --------------------------------------------------------------
        # Create squashfs
        # --------------------------------------------------------------

        displayer.update_status('generate_page__create_squashfs', PROCESSING)
        time.sleep(SLEEP_0500_MS)

        # TODO: Should we check model.layout.squashfs_file_name, instead
        # of model.layout.minimal_squashfs_file_name, as on the extract
        # page?
        if model.options.reuse_squashfs_image:
            # Fast mode: verify that the compressed Linux file system
            # from a previous Generate run exists, and reuse it (skip
            # recompressing the customized Linux file system).
            directory = model.layout.squashfs_directory
            file_name = model.layout.squashfs_file_name
            reuse_target_file_path = os.path.join(model.project.custom_disk_directory, directory, file_name)
            logger.log_value('Reuse the existing compressed Linux file system', reuse_target_file_path)
            if not os.path.isfile(reuse_target_file_path):
                message = 'Error. No compressed Linux file system found. Run the normal Generate first.'
                displayer.update_label('generate_page__create_squashfs_message', message, True)
                displayer.update_status('generate_page__create_squashfs', ERROR)
                return  # Stay on this page.
            displayer.update_status('generate_page__create_squashfs', OK)
            displayer.update_label('generate_page__create_squashfs_message', 'Reused the existing compressed Linux file system.', False)
            is_error = False
        elif not model.layout.minimal_squashfs_file_name:

            # There is only one squashfs file.

            total_files = 1

            # Root environment
            file_number = 0  # 1
            source_file_path = model.project.custom_root_directory
            directory = model.layout.squashfs_directory
            file_name = model.layout.squashfs_file_name
            target_file_path = os.path.join(model.project.custom_disk_directory, directory, file_name)

            message = 'Compressing the Linux file system.'
            displayer.update_label('generate_page__create_squashfs_message', message, False)

            is_error = create_squashfs(source_file_path, target_file_path, file_number, total_files)
            logger.log_value('Done compressing', f'{file_number + 1} of {total_files}: {file_name}')

        else:

            # There are multiple squashfs files.

            total_files = 2

            # ----------------------------------------------------------
            # Root Environment
            # ----------------------------------------------------------

            file_number = 0  # 1
            source_file_path = model.project.custom_root_directory
            directory = model.layout.squashfs_directory
            file_name = model.layout.minimal_squashfs_file_name
            target_file_path = os.path.join(model.project.custom_disk_directory, directory, file_name)

            file_number_text = constructor.number_as_text(file_number + 1)
            total_files_text = constructor.number_as_text(total_files)
            message = f'Compressing Linux file system {file_number_text} of {total_files_text}.'
            displayer.update_label('generate_page__create_squashfs_message', message, False)

            is_error = create_squashfs(source_file_path, target_file_path, file_number, total_files)

            if is_error: return  # Stay on this page.
            logger.log_value('Done compressing', f'{file_number + 1} of {total_files}: {file_name}')

            # ----------------------------------------------------------
            # Live Environment
            # ----------------------------------------------------------

            file_number = 1  # 2
            source_file_path = model.project.custom_live_directory
            directory = model.layout.squashfs_directory
            file_name = model.layout.live_squashfs_file_name
            target_file_path = os.path.join(model.project.custom_disk_directory, directory, file_name)

            file_number_text = constructor.number_as_text(file_number + 1)
            total_files_text = constructor.number_as_text(total_files)
            message = f'Compressing Linux file system {file_number_text} of {total_files_text}.'
            displayer.update_label('generate_page__create_squashfs_message', message, False)

            is_error = create_squashfs(source_file_path, target_file_path, file_number, total_files)

            if is_error: return  # Stay on this page.
            logger.log_value('Done compressing', f'{file_number + 1} of {total_files}: {file_name}')

            # TODO: Convert this into a function.
            # Create a link to minimal_squashfs_file_name from standard_squashfs_file_name.
            directory_path = os.path.join(model.project.custom_disk_directory, model.layout.squashfs_directory)
            file_name = model.layout.minimal_squashfs_file_name
            link_name = model.layout.standard_squashfs_file_name
            _, _, signal_status = file_utilities.create_link(directory_path, file_name, link_name)
            if signal_status:
                # logger.log_value('Error. Unable to create link', f'{link_name} to {file_name}')
                message = 'Error. Unable to link to the standard Linux file system.'
                displayer.update_label('generate_page__create_squashfs_message', message, True)
                displayer.update_status('generate_page__create_squashfs', ERROR)
                # return True  # (Error)
                return

        message = 'Success.'
        displayer.update_label('generate_page__create_squashfs_message', message, False)
        displayer.update_status('generate_page__create_squashfs', OK)

        sys.stdout.flush()  # Flush the output before proceeding.
        if is_error: return  # Stay on this page.
        time.sleep(SLEEP_0500_MS)

        # --------------------------------------------------------------
        # Update file system size
        # --------------------------------------------------------------

        displayer.update_status('generate_page__update_file_system_size', PROCESSING)
        time.sleep(SLEEP_0500_MS)
        is_error = update_file_system_size()
        if is_error: return  # Stay on this page.
        time.sleep(SLEEP_0500_MS)

        # --------------------------------------------------------------
        # Update disk and installer information
        # --------------------------------------------------------------

        displayer.update_status('generate_page__update_disk_and_installer_info', PROCESSING)
        time.sleep(SLEEP_0500_MS)
        is_error = update_disk_and_installer_info()
        if is_error: return  # Stay on this page.
        time.sleep(SLEEP_0500_MS)

        # --------------------------------------------------------------
        # Update MD5 checksums
        # --------------------------------------------------------------

        displayer.update_status('generate_page__update_checksums', PROCESSING)
        time.sleep(SLEEP_0500_MS)
        is_error = update_checksums()
        if is_error: return  # Stay on this page.
        time.sleep(SLEEP_0500_MS)

        # --------------------------------------------------------------
        # Check disk size
        # --------------------------------------------------------------

        displayer.update_status('generate_page__check_custom_disk_size', PROCESSING)
        time.sleep(SLEEP_0500_MS)
        is_error = check_custom_disk_directory_size()
        if is_error: return  # Stay on this page.
        time.sleep(SLEEP_0500_MS)

        # --------------------------------------------------------------
        # Create links for attributes
        # --------------------------------------------------------------

        # This should be fast, so no need to display progress.

        create_links_for_attributes()

        # --------------------------------------------------------------
        # Create disk image
        # --------------------------------------------------------------

        displayer.update_status('generate_page__create_iso_image', PROCESSING)
        time.sleep(SLEEP_0500_MS)
        is_error = create_iso_image()
        sys.stdout.flush()  # Flush the output before proceeding.
        if is_error: return  # Stay on this page.
        time.sleep(SLEEP_0500_MS)

        # --------------------------------------------------------------
        # Calculate disk image checksum
        # --------------------------------------------------------------

        displayer.update_status('generate_page__calculate_iso_image_checksum', PROCESSING)
        time.sleep(SLEEP_0500_MS)
        is_error = calculate_checksum_for_iso()
        if is_error: return  # Stay on this page.
        time.sleep(SLEEP_0500_MS)

        # Success. Pause to allow the user to see the page.
        time.sleep(SLEEP_0500_MS)

        return 'finish'

    else:

        logger.log_value('Error', f'{BOLD_RED}Unknown action for enter{NORMAL}')

        return 'unknown'


def leave(action, new_page=None):
    """
    Preform functions on this page before leaving it. This function is
    executed while this page is visible.

    Args:
    action : str
        The action on this page.
    old_page : str
        The next page to show; optional.

    Returns:
    : None
        To continue to the next page.
    error : str
        To automatically transition to an error page.
    """

    if action == 'back':

        displayer.reset_buttons(is_back_sensitive=False, is_next_sensitive=False)

        return

    elif action == 'error':

        displayer.reset_buttons(is_back_sensitive=False, is_next_sensitive=False)

        return

    elif action == 'finish':

        displayer.reset_buttons(is_back_sensitive=False, is_next_sensitive=False)

        return

    elif action == 'quit':

        displayer.reset_buttons(is_back_sensitive=False, is_next_sensitive=False)

        options_page.preseed_tab.remove_tree()
        options_page.boot_tab.remove_tree()

        # Save the model values.
        # model.project.configuration.save()

        iso_utilities.unmount_iso_and_delete_mount_point(model.project.iso_mount_point)

        return

    else:

        logger.log_value('Error', f'{BOLD_RED}Unknown action for leave{NORMAL}')

        displayer.reset_buttons(is_back_sensitive=False, is_next_sensitive=False)

        iso_utilities.unmount_iso_and_delete_mount_point(model.project.iso_mount_point)

        return 'unknown'

    return


########################################################################
# Handler Functions
########################################################################

# N/A

########################################################################
# Support Functions
########################################################################

# ----------------------------------------------------------------------
# Copy Disk Kernel Files Functions
# ----------------------------------------------------------------------


def _select_kernel_index():
    """
    Get the index of the selected kernel from the kernel tab list.

    The kernel details rows are:
      0: version_name, 1: vmlinuz_file_name, 2: new_vmlinuz_file_name,
      3: initrd_file_name, 4: new_initrd_file_name, 5: directory,
      6: note, 7: is_selected.

    Returns:
    selected_index : int
        The index of the selected kernel (0, if none is selected).
    """

    list_store = model.builder.get_object('kernel_tab__list_store')
    for selected_index, kernel_details in enumerate(list_store):
        if kernel_details[7]:
            break
    else:
        selected_index = 0
    logger.log_value('The selected kernel is index number', selected_index)
    return selected_index


def _disk_uses_dracut_live_root():
    """
    Return True when any boot configuration of the custom disk passes a
    ``root=live:`` parameter to the kernel.

    A live root is handled by the dracut ``dmsquash-live`` module, so the
    initrd used by such a disk must contain that module. This is a
    property of the boot configuration, not of the distribution family:
    Fedora disks use it, and so do dracut-based Debian family disks such
    as Ubuntu-Mini.
    """

    for file_path, text in _for_each_boot_configuration_file():
        if re.search(r'root=live:', text, re.IGNORECASE):
            logger.log_value(
                'The disk uses a dracut live root',
                os.path.relpath(file_path, model.project.custom_disk_directory))
            return True
    return False


def _live_kernel_install_hint(release_name):
    """Return the chroot command that installs the matching kernel."""

    if model.project.distro_family == 'fedora':
        return f'sudo dnf install -y kernel-core-{release_name}'
    return f'sudo apt install -y linux-image-{release_name}'


def _live_dracut_install_hint():
    """Return the chroot command that installs the dracut live modules."""

    if model.project.distro_family == 'fedora':
        return 'sudo dnf install -y dracut dracut-live dracut-squash dracut-config-generic'
    return 'sudo apt install -y dracut dracut-live  (or a dracut build providing dmsquash-live)'


def copy_kernel_files():
    """
    Copies vmlinuz & initrd files to the custom disk.
    """

    # ------------------------------------------------------------------
    # Vmlinuz & Initrd
    # ------------------------------------------------------------------

    # Fedora family disks (Fedora, CentOS Stream, RHEL, etc.): the boot
    # configurations reference the boot files by absolute paths inside
    # the disk image (for example, "/boot/x86_64/loader/linux"), and
    # the boot directory is typically not identified (the casper
    # concept is Debian family specific). Apply the selected kernel to
    # the files that the boot configurations actually reference.
    if model.project.distro_family == 'fedora':
        time.sleep(SLEEP_0500_MS)
        return _copy_fedora_kernel_files(_select_kernel_index())

    time.sleep(SLEEP_0500_MS)

    # Debian family disks normally use casper + initramfs-tools, which do
    # not need the dracut live modules. However, some Debian family
    # images (for example Ubuntu-Mini) boot through dracut and pass
    # root=live:... to the kernel. Detect that from the boot
    # configuration so that such disks get the same live initramfs
    # protection as Fedora family disks.
    uses_live_root = _disk_uses_dracut_live_root()

    logger.log_label('Identify the selected kernel')

    # Get the selected kernel.

    # 0: version_name
    # 1: vmlinuz_file_name
    # 2: new_vmlinuz_file_name
    # 3: initrd_file_name
    # 4: new_initrd_file_name
    # 5: directory
    # 6: note
    # 7: is_selected

    list_store = model.builder.get_object('kernel_tab__list_store')
    for selected_index, kernel_details in enumerate(list_store):
        if kernel_details[7]:
            break
    else:
        selected_index = 0
    logger.log_value('The selected kernel is index number', selected_index)

    # Get the selected directory.
    source_directory = list_store[selected_index][5]

    # Get the source of the selected kernel (ISO or chroot). Gtk.TreeModelRow
    # is indexable but has no len(); check the model's column count.
    source = list_store[selected_index][8] if list_store.get_n_columns() > 8 else model.kernel_source
    source = source or model.kernel_source

    # Get the target directory.
    target_directory = os.path.join(model.project.custom_disk_directory, model.layout.casper_directory)

    # displayer.update_progress_bar_percent('generate_page__copy_boot_files_progress_bar', 0)

    # ------------------------------------------------------------------
    # Vmlinuz
    # ------------------------------------------------------------------

    logger.log_label('Update the vmlinuz boot file')

    source_file_name = list_store[selected_index][1]
    source_file_path = os.path.join(source_directory, source_file_name)
    target_file_name = list_store[selected_index][2]
    target_file_path = os.path.join(target_directory, target_file_name)
    user = getpass.getuser()

    # Delete existing vmlinuz* files in the target directory. Do not
    # remove a file if it matches the target file name, because it will
    # be efficiently updated by rsync.
    file_path_pattern = os.path.join(target_directory, 'vmlinuz*')
    file_utilities.delete_files_with_pattern(file_path_pattern, [target_file_path])

    # Copy the new vmlinuz file.
    try:
        _copy_kernel_file(source_file_path, target_file_path, user, file_number=0, total_files=2)
    except InterruptException as exception:
        # message = '<span foreground="red">Error. Unable to update the vmlinuz boot file.</span>'
        message = 'Error. Unable to update the vmlinuz boot file.'
        displayer.update_label('generate_page__copy_boot_files_message', message, True)
        displayer.update_status('generate_page__copy_boot_files', ERROR)
        logger.log_value('Propagate exception', exception)
        raise exception
    except Exception as exception:
        # message = '<span foreground="red">Error. Unable to update the vmlinuz boot file.</span>'
        message = 'Error. Unable to update the vmlinuz boot file.'
        displayer.update_label('generate_page__copy_boot_files_message', message, True)
        displayer.update_status('generate_page__copy_boot_files', ERROR)
        logger.log_value('Do not propagate exception', exception)
        return True  # (Error)

    # Workaround for Pop!_OS.
    # Create a symlink from vmlinuz.efi to vmlinuz.
    # Workaround for Bug #1900917, "Kernel Panic on Boot After
    # Installation (No initrd in grub.cfg)."
    # Reference Bug #1898749, "Pop!_OS expects vmlinuz on the ISO to
    # have the *.efi extension."
    # Reference Bug #1895770, "Pop!_OS expects the initramfs bootstrap
    # file to be explicitly named "initrd.gz"
    is_pop_os_based = constructor.os_is_distribution('pop', model.project.custom_root_directory)
    if is_pop_os_based:
        directory_path = target_directory
        file_name = target_file_name
        link_name = 'vmlinuz.efi'
        logger.log_value('For Pop!_OS, create link', f'from {link_name} to {file_name} in {directory_path}')
        file_utilities.create_link(directory_path, file_name, link_name)

    # ------------------------------------------------------------------
    # Initrd
    # ------------------------------------------------------------------

    logger.log_label('Update the initrd boot file')

    source_file_name = list_store[selected_index][3]
    source_file_path = os.path.join(source_directory, source_file_name)
    target_file_name = list_store[selected_index][4]
    target_file_path = os.path.join(target_directory, target_file_name)
    user = getpass.getuser()

    # A live root needs a dracut live initramfs. When the kernel comes
    # from the chroot, its regular installed-system initramfs is
    # hostonly and lacks dmsquash-live, so rebuild it in the chroot
    # before copying it onto the disk.
    if uses_live_root and source == 'chroot':
        version_name = list_store[selected_index][0]
        vmlinuz_file_name = list_store[selected_index][1]
        release_name = _get_kernel_release_name(vmlinuz_file_name, version_name)

        is_error, message = _rebuild_live_initramfs(source_file_name, version_name, release_name)
        if is_error:
            displayer.update_label('generate_page__copy_boot_files_message', message, True)
            displayer.update_status('generate_page__copy_boot_files', ERROR)
            return True  # (Error)

        is_valid, message = _validate_live_initramfs(source_file_path, version_name, release_name)
        if not is_valid:
            displayer.update_label('generate_page__copy_boot_files_message', message, True)
            displayer.update_status('generate_page__copy_boot_files', ERROR)
            return True  # (Error)

    # Delete existing initrd* files in the target directory. Do not
    # remove a file if it matches the target file name, because it will
    # be efficiently updated by rsync.
    file_path_pattern = os.path.join(target_directory, 'initrd*')
    file_utilities.delete_files_with_pattern(file_path_pattern, [target_file_path])

    # Copy the new initrd file.
    try:
        _copy_kernel_file(source_file_path, target_file_path, user, file_number=1, total_files=2)
    except InterruptException as exception:
        # displayer.update_label('generate_page__copy_boot_files_message', '<span foreground="red">Error. Unable to update the initrd boot file.</span>')
        message = 'Error. Unable to update the initrd boot file.'
        displayer.update_label('generate_page__copy_boot_files_message', message, True)
        displayer.update_status('generate_page__copy_boot_files', ERROR)
        logger.log_value('Propagate exception', exception)
        raise exception
    except Exception as exception:
        # displayer.update_label('generate_page__copy_boot_files_message', '<span foreground="red">Error. Unable to update the initrd boot file.</span>')
        message = 'Error. Unable to update the initrd boot file.'
        displayer.update_label('generate_page__copy_boot_files_message', message, True)
        displayer.update_status('generate_page__copy_boot_files', ERROR)
        logger.log_value('Do not propagate exception', exception)
        return True  # (Error)

    # Verify that the initrd written to the disk can actually handle
    # root=live:CDLABEL=... . This does not require lsinitrd on the host.
    if uses_live_root:
        has_live = _initramfs_has_live_modules(target_file_path)
        if has_live is False:
            if source == 'chroot':
                hint = (
                    f'The kernel release must match /lib/modules ({release_name}).'
                    f'{os.linesep}Open the Terminal page and run: '
                    f'{_live_kernel_install_hint(release_name)}'
                    f'{os.linesep}{_live_dracut_install_hint()}'
                )
            else:
                hint = 'Select the original ISO kernel as the source on the Kernel tab.'
            message = (
                f'Error. The initrd written to {target_file_name} does not contain the dracut '
                'dmsquash-live module. The generated ISO would stop in dracut with '
                '"Don\'t know how to handle root=live:...".'
                f'{os.linesep}{hint}'
            )
            logger.log_value('Error. The initrd on the disk is not a live initramfs', target_file_name)
            displayer.update_label('generate_page__copy_boot_files_message', message, True)
            displayer.update_status('generate_page__copy_boot_files', ERROR)
            return True  # (Error)

    # Workaround for Pop!_OS.
    # Create a symlink from initrd.gz to initrd.*.
    # Workaround for Bug #1900917, "Kernel Panic on Boot After
    # Installation (No initrd in grub.cfg)."
    # Reference Bug #1898749, "Pop!_OS expects vmlinuz on the ISO to
    # have the *.efi extension."
    # Reference Bug #1895770, "Pop!_OS expects the initramfs bootstrap
    # file to be explicitly named "initrd.gz"
    is_pop_os_based = constructor.os_is_distribution('pop', model.project.custom_root_directory)
    if is_pop_os_based:
        directory_path = target_directory
        file_name = target_file_name
        link_name = 'initrd.gz'
        logger.log_value('For Pop!_OS, create link', f'from {link_name} to {file_name} in {directory_path}')
        file_utilities.create_link(directory_path, file_name, link_name)

    message = 'Success.'
    displayer.update_label('generate_page__copy_boot_files_message', message, False)
    displayer.update_status('generate_page__copy_boot_files', OK)
    return False  # (No error)


def _resolve_boot_file_path(config_file_path, file_name):
    """
    Resolve a kernel/initrd path referenced by a boot configuration file.
    Isolinux configurations usually use relative names such as
    "initrd=initrd.img", while GRUB uses absolute paths such as
    "/images/pxeboot/initrd.img".
    """

    if file_name.startswith('/'):
        return posixpath.normpath(file_name)

    config_directory = os.path.dirname(config_file_path)
    relative_directory = os.path.relpath(config_directory, model.project.custom_disk_directory)
    relative_directory = relative_directory.replace(os.path.sep, '/')
    if relative_directory in ('.', ''):
        return posixpath.normpath('/' + file_name)
    return posixpath.normpath('/' + relative_directory + '/' + file_name)


def _decompress_initramfs(data, file_path):
    """
    Return the uncompressed cpio bytes of an initramfs, or None when the
    compression format is not supported on this host.
    """

    if data[:2] == b'\x1f\x8b':
        return gzip.decompress(data)
    if data[:6] == b'\xfd7zXZ\x00':
        return lzma.decompress(data)
    if data[:3] == b'BZh':
        return bz2.decompress(data)
    if data[:6] in (b'070701', b'070702'):
        return data  # Already an uncompressed newc cpio archive.

    # zstd is the dracut default on recent Fedora releases. Python 3.14
    # ships compression.zstd; older hosts may have the zstandard module or
    # the zstd command line tool.
    if data[:4] == b'\x28\xb5\x2f\xfd':
        try:
            from compression import zstd
            return zstd.decompress(data)
        except Exception:
            pass
        try:
            import zstandard
            return zstandard.ZstdDecompressor().decompress(data)
        except Exception:
            pass
        if shutil.which('zstd'):
            result = subprocess.run(
                ['zstd', '-dc', file_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            if result.returncode == 0:
                return result.stdout
        return None

    # lz4 is less common but still used by some dracut configurations.
    if data[:4] == b'\x04\x22\x4d\x18':
        if shutil.which('lz4'):
            result = subprocess.run(
                ['lz4', '-dc', file_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            if result.returncode == 0:
                return result.stdout
        return None

    return None


def _initramfs_has_live_modules(file_path):
    """
    Check an initramfs for the dracut live modules without relying on
    lsinitrd being installed on the host.

    Returns True / False, or None when the format can not be inspected.
    """

    try:
        with open(file_path, 'rb') as file:
            data = file.read()
        uncompressed = _decompress_initramfs(data, file_path)
    except Exception as exception:
        logger.log_value('Warning. Unable to inspect initramfs', exception)
        return None

    if uncompressed is None:
        logger.log_value('Skip. Unsupported initramfs compression', file_path)
        return None

    return b'dmsquash-live' in uncompressed


def _get_kernel_release_name(vmlinuz_file_name, version_name):
    """
    Return the full kernel release expected by /lib/modules.

    The kernel list may contain a display version that was truncated by
    an older scan (for example "7.3.4-300").  The vmlinuz file name
    carries the complete release ("vmlinuz-7.3.4-300.fc45.x86_64"),
    which is what dracut needs.
    """

    file_name = os.path.basename(str(vmlinuz_file_name or ''))
    release = re.sub(r'^(?:vmlinuz|linux|kernel)[-_]?', '', file_name, flags=re.IGNORECASE)
    release = re.sub(r'\.efi$', '', release, flags=re.IGNORECASE)
    if release and re.search(r'\d', release) and release != file_name:
        return release
    return version_name


def _identify_fedora_loader_targets():
    """
    Identify the boot loader kernel and initrd files of the custom disk
    (Fedora family).

    The paths are collected from the boot configurations copied to the
    custom disk (the "linux", "linuxefi", "kernel", "initrd", and
    "initrdefi" directives, and the "initrd=" token of the isolatedinux
    "APPEND" line), together with a set of common fallback locations.
    Only paths of files that exist on the custom disk are returned, so
    that the boot configurations (including the configuration embedded
    in the EFI system partition image, which can not be rewritten)
    continue to reference files that exist, now holding the selected
    kernel.

    Returns:
    kernel_targets : list of (disk_path, local_path)
    initrd_targets : list of (disk_path, local_path)
    """

    logger.log_label('Identify the Fedora boot loader files')

    kernel_paths = []
    initrd_paths = []
    for file_path, text in _for_each_boot_configuration_file():
        # GRUB uses absolute paths; Isolinux commonly uses relative names.
        for match in re.finditer(r'(?im)^\s*(?:linux|linuxefi|kernel)\s+(?:\([^\s)]+\)\s*)?([^\s"$]+)', text):
            kernel_paths.append(_resolve_boot_file_path(file_path, match.group(1)))
        for match in re.finditer(r'(?im)^\s*(?:initrd|initrdefi)\s+(?:\([^\s)]+\)\s*)?([^\s"$]+)', text):
            initrd_paths.append(_resolve_boot_file_path(file_path, match.group(1)))
        for match in re.finditer(r'(?i)\binitrd=([^\s"$]+)', text):
            initrd_paths.append(_resolve_boot_file_path(file_path, match.group(1)))

    # Common fallback locations (in case the configurations reference
    # the files through variables or live inside an EFI image).
    for path in (
        '/boot/x86_64/loader/linux',
        '/boot/x86_64/loader/kernel',
        '/images/pxeboot/vmlinuz',
        '/isolinux/vmlinuz',
    ):
        kernel_paths.append(path)
    for path in (
        '/boot/x86_64/loader/initrd',
        '/images/pxeboot/initrd.img',
        '/isolinux/initrd.img',
        '/isolinux/initrd0.img',
    ):
        initrd_paths.append(path)

    def resolve(paths):
        targets = []
        for disk_path in dict.fromkeys(paths):
            local_path = os.path.join(model.project.custom_disk_directory, disk_path.lstrip('/\\'))
            if os.path.isfile(local_path):
                targets.append((disk_path, local_path))
        return targets

    kernel_targets = resolve(kernel_paths)
    initrd_targets = resolve(initrd_paths)
    logger.log_value('The boot loader kernel files are', [disk_path for disk_path, _ in kernel_targets])
    logger.log_value('The boot loader initrd files are', [disk_path for disk_path, _ in initrd_targets])
    return kernel_targets, initrd_targets


def _validate_live_initramfs(initrd_file_path, version_name, release_name):
    """
    Verify that a chroot initramfs contains the dracut live modules
    required by a Fedora live ISO. An initramfs generated by a normal
    installed-system dracut run is hostonly and lacks dmsquash-live;
    copying it onto the ISO makes the guest stop in dracut with a
    "root=live:... is not handled" fatal error.

    The archive is inspected directly, without relying on lsinitrd being
    installed on the host. lsinitrd is used only as a fallback when the
    compression format cannot be read directly.

    Returns:
    (is_valid, message)
    """

    has_live = _initramfs_has_live_modules(initrd_file_path)
    if has_live is True:
        logger.log_value('The selected initramfs contains the dracut live modules', release_name)
        return True, ''

    if has_live is None:
        if shutil.which('lsinitrd'):
            try:
                result = subprocess.run(
                    ['lsinitrd', initrd_file_path],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    universal_newlines=True,
                    timeout=120,
                )
                if 'dmsquash' in result.stdout.lower():
                    logger.log_value('The selected initramfs contains the dracut live modules (lsinitrd)', release_name)
                    return True, ''
            except Exception as exception:
                logger.log_value('Warning. Unable to run lsinitrd on the selected initramfs', exception)
        logger.log_value('Skip. Cannot determine the compression of the selected initramfs', initrd_file_path)
        return True, ''

    message = (
        'Error. The selected chroot initramfs does not contain the dracut live modules '
        '(dmsquash-live). The generated ISO would not boot. '
        'Make sure the kernel package is installed, then run in the chroot terminal:'
        f'{os.linesep}{_live_kernel_install_hint(release_name)}'
        f'{os.linesep}{_live_dracut_install_hint()}'
        f'{os.linesep}'
        f'dracut --force --no-hostonly --add "dmsquash-live livenet" /boot/initramfs-{release_name}.img {release_name}'
        f'{os.linesep}'
        'Then click Refresh list on the Kernel tab and generate again.'
    )
    logger.log_value('Error. The selected initramfs is not a live initramfs', release_name)
    return False, message


def _rebuild_live_initramfs(initrd_file_name, version_name, release_name):
    """
    Rebuild the selected initramfs inside the chroot with the dracut live
    modules. A regular installed-system initramfs can not parse root=live:...
    and would make the generated ISO stop in dracut at boot.

    Returns:
    (is_error, message)
    """

    program = os.path.join(model.application.directory, 'commands', 'rebuild-live-initramfs')
    command = [
        'pkexec', program,
        model.project.custom_root_directory,
        version_name,
        initrd_file_name,
        release_name,
    ]

    logger.log_value('Rebuilding live initramfs for', release_name)
    displayer.update_label(
        'generate_page__copy_boot_files_message',
        f'Rebuilding the live initramfs for kernel {release_name} ...',
        False)

    def progress_callback(percent):
        displayer.update_progress_bar_percent('generate_page__copy_boot_files_progress_bar', percent)

    try:
        track_progress(command, progress_callback, working_directory=os.path.sep)
    except InterruptException as exception:
        logger.log_value('Propagate exception', exception)
        raise exception
    except Exception as exception:
        message = (
            'Error. Unable to rebuild the live initramfs inside the chroot.'
            f'{os.linesep}The kernel release must match a directory under /lib/modules '
            f'(expected: {release_name}).'
            f'{os.linesep}Open the Terminal page and install the matching kernel and live dracut modules:'
            f'{os.linesep}{_live_kernel_install_hint(release_name)}'
            f'{os.linesep}{_live_dracut_install_hint()}'
        )
        logger.log_value('Error. Unable to rebuild the live initramfs', exception)
        return True, message

    # Reset the bar; the kernel/initrd copy below reuses it.
    displayer.update_progress_bar_percent('generate_page__copy_boot_files_progress_bar', 0)
    return False, ''


def _copy_fedora_kernel_files(selected_index):
    """
    Apply the selected kernel to the Fedora family boot loader files
    (see _identify_fedora_loader_targets()). The kernel may come from
    the original ISO or from the chroot; both are selected on the
    Kernel tab.

    Arguments:
    selected_index : int
        The index of the selected kernel in the kernel list.

    Returns:
    is_error : bool
        True if an error occurred, otherwise False.
    """

    list_store = model.builder.get_object('kernel_tab__list_store')
    version_name = list_store[selected_index][0]
    vmlinuz_file_name = list_store[selected_index][1]
    initrd_file_name = list_store[selected_index][3]
    source_directory = list_store[selected_index][5]
    # Gtk.TreeModelRow is indexable but has no len(); check the model's
    # column count instead of the row's length.
    source = list_store[selected_index][8] if list_store.get_n_columns() > 8 else model.kernel_source
    source = source or model.kernel_source
    release_name = _get_kernel_release_name(vmlinuz_file_name, version_name)
    user = getpass.getuser()

    kernel_targets, initrd_targets = _identify_fedora_loader_targets()
    if not kernel_targets and not initrd_targets:
        # The layout does not expose replaceable loader files (for
        # example, a unified kernel image). Keep the original files.
        logger.log_value('Warning. The boot loader kernel files were not found on the custom disk', version_name)
        message = f'Success. The boot files of this disk layout were not found; the original boot files are retained (kernel version {version_name} is not applied).'
        displayer.update_label('generate_page__copy_boot_files_message', message, False)
        displayer.update_status('generate_page__copy_boot_files', OK)
        return False  # (No error)

    if source == 'chroot':
        # A chroot kernel needs a live initramfs, not the hostonly initramfs
        # that dnf/dracut creates for an installed system.
        is_error, message = _rebuild_live_initramfs(initrd_file_name, version_name, release_name)
        if is_error:
            displayer.update_label('generate_page__copy_boot_files_message', message, True)
            displayer.update_status('generate_page__copy_boot_files', ERROR)
            return True  # (Error)

        initrd_source_path = os.path.join(source_directory, initrd_file_name)
        is_valid, message = _validate_live_initramfs(initrd_source_path, version_name, release_name)
        if not is_valid:
            displayer.update_label('generate_page__copy_boot_files_message', message, True)
            displayer.update_status('generate_page__copy_boot_files', ERROR)
            return True  # (Error)

    total_files = len(kernel_targets) + len(initrd_targets)
    file_number = 0
    logger.log_value('The kernel to apply to the boot loader files', version_name)
    try:
        for disk_path, target_file_path in kernel_targets:
            logger.log_value('Replacing the boot loader kernel', disk_path)
            _copy_kernel_file(os.path.join(source_directory, vmlinuz_file_name), target_file_path, user, file_number, total_files)
            file_number += 1
        for disk_path, target_file_path in initrd_targets:
            logger.log_value('Replacing the boot loader initrd', disk_path)
            _copy_kernel_file(os.path.join(source_directory, initrd_file_name), target_file_path, user, file_number, total_files)
            file_number += 1
    except InterruptException as exception:
        message = 'Error. Unable to apply the selected kernel to the boot loader files.'
        displayer.update_label('generate_page__copy_boot_files_message', message, True)
        displayer.update_status('generate_page__copy_boot_files', ERROR)
        logger.log_value('Propagate exception', exception)
        raise exception
    except Exception as exception:
        message = 'Error. Unable to apply the selected kernel to the boot loader files.'
        displayer.update_label('generate_page__copy_boot_files_message', message, True)
        displayer.update_status('generate_page__copy_boot_files', ERROR)
        logger.log_value('Do not propagate exception', exception)
        return True  # (Error)

    # Verify that every initrd file now on the disk can actually parse
    # root=live:CDLABEL=... . This does not require lsinitrd on the host.
    for disk_path, target_file_path in initrd_targets:
        has_live = _initramfs_has_live_modules(target_file_path)
        if has_live is False:
            if source == 'chroot':
                hint = (
                    f'The kernel release must match /lib/modules ({release_name}).'
                    f'{os.linesep}Open the Terminal page and run: '
                    f'{_live_dracut_install_hint()}'
                    f'{os.linesep}'
                    f'dracut --force --no-hostonly --add "dmsquash-live livenet" /boot/initramfs-{release_name}.img {release_name}'
                )
            else:
                hint = 'Select the original ISO kernel as the source on the Kernel tab.'
            message = (
                f'Error. The initrd written to {disk_path} does not contain the dracut dmsquash-live module. '
                'The generated ISO would stop in dracut with "Don\'t know how to handle root=live:...".'
                f'{os.linesep}{hint}'
            )
            logger.log_value('Error. The initrd on the disk is not a live initramfs', disk_path)
            displayer.update_label('generate_page__copy_boot_files_message', message, True)
            displayer.update_status('generate_page__copy_boot_files', ERROR)
            return True  # (Error)

    logger.log_value('Note', 'For a chroot kernel, Cubic regenerates and verifies the live initramfs with dmsquash-live before copying it to the disk.')
    logger.log_value('Kernel release applied to /lib/modules lookup', release_name)
    source_text = 'ISO' if source == 'iso' else 'chroot (live initramfs regenerated)'
    message = f'Success. Applied the {source_text} kernel version {release_name} to the disk boot files.'
    displayer.update_label('generate_page__copy_boot_files_message', message, False)
    displayer.update_status('generate_page__copy_boot_files', OK)
    return False  # (No error)


def _copy_kernel_file(source_file_path, target_file_path, user, file_number, total_files):
    """
    Raises exception.
    """

    logger.log_label(f'Copy file number {file_number+1} of {total_files}')

    logger.log_value('The source file path is', source_file_path)
    logger.log_value('The target file path is', target_file_path)

    program = os.path.join(model.application.directory, 'commands', 'copy-path')
    command = ['pkexec', program, source_file_path, target_file_path, user]

    # The progress callback function.
    def progress_callback(percent):
        total_percent = (FINAL_PERCENT * file_number + percent) / total_files
        displayer.update_progress_bar_percent('generate_page__copy_boot_files_progress_bar', total_percent)
        if total_percent % 10 == 0:
            logger.log_value('Completed', f'{total_percent:n}%')

    track_progress(command, progress_callback, working_directory=os.path.sep)


# ----------------------------------------------------------------------
# Create Squashfs Functions
# ----------------------------------------------------------------------


def create_squashfs(source_file_path, target_file_path, file_number, total_files):

    logger.log_label('Compress the Linux file system')
    logger.log_value('The source file path is', source_file_path)
    logger.log_value('The target file path is', target_file_path)

    message = f'Using {model.options.compression} compression.'
    displayer.update_label('generate_page__create_squashfs_message', message, False)

    # Create the standard squashfs file, such as:
    # • filesystem.squashfs
    # • minimal.standard.squashfs
    # • ubuntu-server-minimal.ubuntu-server.squashfs
    # • etc.

    # Pkexec is required.
    program = os.path.join(model.application.directory, 'commands', 'compress-root')
    command = ['pkexec', program, source_file_path, target_file_path, model.options.compression]

    # Show % in progress by setting text to None.
    # displayer.update_progress_bar_text('generate_page__create_squashfs_progress_bar', None)
    displayer.update_progress_bar_text('generate_page__create_squashfs_progress_bar', f'0.0{GAP}%')

    # The progress callback function.
    def progress_callback(percent):
        # total_percent = Start % + Δ %
        total_percent = (FINAL_PERCENT * file_number + percent) / total_files
        # displayer.update_progress_bar_percent('generate_page__create_squashfs_progress_bar', total_percent)
        displayer.update_progress_bar_text('generate_page__create_squashfs_progress_bar', f'{locale.format_string("%.1f", total_percent, True)}{GAP}%')
        displayer.update_progress_bar_percent('generate_page__create_squashfs_progress_bar', total_percent)
        if total_percent % 5 == 0:
            logger.log_value('Completed', f'{total_percent:n}%')

    try:
        # The working directory is explicitly set to the root directory
        # (which always exists), so that the process is immune to the
        # application's inherited working directory being deleted or
        # unmounted.
        track_progress(command, progress_callback, working_directory=os.path.sep)
    except InterruptException as exception:
        if any(re.findall(r'exceeds free space|No space left|out of space', str(exception), re.IGNORECASE)):
            # message = '<span foreground="red">Error. Not enough space on the disk.</span>'
            message = 'Error. Not enough space on the disk.'
        else:
            # message = '<span foreground="red">Error. Unable to create the compressed Linux file system.</span>'
            message = 'Error. Unable to create the compressed Linux file system.'
        displayer.update_label('generate_page__create_squashfs_message', message, True)
        displayer.update_status('generate_page__create_squashfs', ERROR)
        logger.log_value('Propagate exception', exception)
        raise exception
    except Exception as exception:
        if any(re.findall(r'exceeds free space|No space left|out of space', str(exception), re.IGNORECASE)):
            # message = '<span foreground="red">Error. Not enough space on the disk.</span>'
            message = 'Error. Not enough space on the disk.'
        else:
            # message = '<span foreground="red">Error. Unable to create the compressed Linux file system.</span>'
            message = 'Error. Unable to create the compressed Linux file system.'
        displayer.update_label('generate_page__create_squashfs_message', message, True)
        displayer.update_status('generate_page__create_squashfs', ERROR)
        logger.log_value('Do not propagate exception', exception)
        return True  # (Error)

    return False  # (No error)


def create_squashfs_01(source_file_path, target_file_path, file_number, total_files):

    logger.log_label('Compress the Linux file system')
    logger.log_value('The source file path is', source_file_path)
    logger.log_value('The target file path is', target_file_path)

    message = f'Using {model.options.compression} compression.'
    displayer.update_label('generate_page__create_squashfs_message', message, False)

    if total_files > 1:
        file_number_text = constructor.number_as_text(file_number + 1)
        total_files_text = constructor.number_as_text(total_files)
        message = f'Compressing Linux file system {file_number_text} of {total_files_text}.'
    else:
        message = 'Compressing the Linux file system.'
    displayer.update_label('generate_page__create_squashfs_message', message, False)

    # The total number of remaining compress steps, excluding the first
    # compress step. This value is only used when there is more than one
    # file to compress.
    total_remaining_steps = (total_files - 1) * 2

    # The number of the current compress step, excluding the first
    # compress step. This value is only used when there is more than one
    # file to compress.
    remaining_step_number = (file_number * 2) - 2

    # Create the standard squashfs file, such as:
    # • filesystem.squashfs
    # • minimal.standard.squashfs
    # • ubuntu-server-minimal.ubuntu-server.squashfs
    # • etc.

    # Pkexec is required.
    program = os.path.join(model.application.directory, 'commands', 'compress-root')
    command = ['pkexec', program, source_file_path, target_file_path, model.options.compression]

    # Show % in progress by setting text to None.
    # displayer.update_progress_bar_text('generate_page__create_squashfs_progress_bar', None)
    displayer.update_progress_bar_text('generate_page__create_squashfs_progress_bar', f'0.0{GAP}%')

    # The progress callback function.
    def progress_callback(percent):
        # total_percent = Start % + Δ %
        if total_files == 1:
            # Case for a single file: Use the entire progress bar.
            total_percent = percent
        elif file_number == 0:
            # Case for the first file: Use the first half of the
            # progress bar when there is more than one file to compress.
            # Allocate a significant portion of the progress bar to the
            # first file because it is usually the largest and takes
            # the longest to compress.
            total_percent = percent / 2
        else:
            # Case for subsequent files: use the second half of the
            # progress bar, and split it equally between all remaining
            # compress steps.
            total_percent = (FIFTY_PERCENT) +                                                 \
                            (FIFTY_PERCENT * remaining_step_number / total_remaining_steps) + \
                            (percent / 2 / total_remaining_steps)
        # displayer.update_progress_bar_percent('generate_page__create_squashfs_progress_bar', total_percent)
        displayer.update_progress_bar_text('generate_page__create_squashfs_progress_bar', f'{locale.format_string("%.1f", total_percent, True)}{GAP}%')
        displayer.update_progress_bar_percent('generate_page__create_squashfs_progress_bar', total_percent)
        if total_percent % 5 == 0:
            logger.log_value('Completed', f'{total_percent:n}%')

    try:
        track_progress(command, progress_callback, working_directory=os.path.sep)
    except InterruptException as exception:
        if any(re.findall(r'exceeds free space|No space left|out of space', str(exception), re.IGNORECASE)):
            # message = '<span foreground="red">Error. Not enough space on the disk.</span>'
            message = 'Error. Not enough space on the disk.'
        else:
            # message = '<span foreground="red">Error. Unable to create the compressed Linux file system.</span>'
            message = 'Error. Unable to create the compressed Linux file system.'
        displayer.update_label('generate_page__create_squashfs_message', message, True)
        displayer.update_status('generate_page__create_squashfs', ERROR)
        logger.log_value('Propagate exception', exception)
        raise exception
    except Exception as exception:
        if any(re.findall(r'exceeds free space|No space left|out of space', str(exception), re.IGNORECASE)):
            # message = '<span foreground="red">Error. Not enough space on the disk.</span>'
            message = 'Error. Not enough space on the disk.'
        else:
            # message = '<span foreground="red">Error. Unable to create the compressed Linux file system.</span>'
            message = 'Error. Unable to create the compressed Linux file system.'
        displayer.update_label('generate_page__create_squashfs_message', message, True)
        displayer.update_status('generate_page__create_squashfs', ERROR)
        logger.log_value('Do not propagate exception', exception)
        return True  # (Error)

    return False  # (No error)


def create_squashfs_ORIGINAL():

    logger.log_label('Compress the Linux file system')

    directory = model.layout.squashfs_directory

    if model.layout.minimal_squashfs_file_name:
        file_name = model.layout.minimal_squashfs_file_name
    else:
        file_name = model.layout.squashfs_file_name

    source_file_path = model.project.custom_root_directory
    logger.log_value('The source file path is', source_file_path)

    target_file_path = os.path.join(model.project.custom_disk_directory, directory, file_name)
    logger.log_value('The target file path is', target_file_path)

    message = f'Using {model.options.compression} compression.'
    displayer.update_label('generate_page__create_squashfs_message', message, False)

    # Create the standard squashfs file, such as:
    # • filesystem.squashfs
    # • minimal.standard.squashfs
    # • ubuntu-server-minimal.ubuntu-server.squashfs
    # • etc.

    # Pkexec is required.
    program = os.path.join(model.application.directory, 'commands', 'compress-root')
    command = ['pkexec', program, source_file_path, target_file_path, model.options.compression]

    # Show % in progress by setting text to None.
    # displayer.update_progress_bar_text('generate_page__create_squashfs_progress_bar', None)
    displayer.update_progress_bar_text('generate_page__create_squashfs_progress_bar', f'0.0{GAP}%')

    # The progress callback function.
    def progress_callback(percent):
        displayer.update_progress_bar_text('generate_page__create_squashfs_progress_bar', f'{locale.format_string("%.1f", percent, True)}{GAP}%')
        displayer.update_progress_bar_percent('generate_page__create_squashfs_progress_bar', percent)
        if percent % 10 == 0:
            logger.log_value('Completed', f'{percent:n}%')

    try:
        track_progress(command, progress_callback, working_directory=os.path.sep)
    except InterruptException as exception:
        if any(re.findall(r'exceeds free space|No space left|out of space', str(exception), re.IGNORECASE)):
            # message = '<span foreground="red">Error. Not enough space on the disk.</span>'
            message = 'Error. Not enough space on the disk.'
        else:
            # message = '<span foreground="red">Error. Unable to create the compressed Linux file system.</span>'
            message = 'Error. Unable to create the compressed Linux file system.'
        displayer.update_label('generate_page__create_squashfs_message', message, True)
        displayer.update_status('generate_page__create_squashfs', ERROR)
        logger.log_value('Propagate exception', exception)
        raise exception
    except Exception as exception:
        if any(re.findall(r'exceeds free space|No space left|out of space', str(exception), re.IGNORECASE)):
            # message = '<span foreground="red">Error. Not enough space on the disk.</span>'
            message = 'Error. Not enough space on the disk.'
        else:
            # message = '<span foreground="red">Error. Unable to create the compressed Linux file system.</span>'
            message = 'Error. Unable to create the compressed Linux file system.'
        displayer.update_label('generate_page__create_squashfs_message', message, True)
        displayer.update_status('generate_page__create_squashfs', ERROR)
        logger.log_value('Do not propagate exception', exception)
        return True  # (Error)

    # Create a link to minimal_squashfs_file_name from standard_squashfs_file_name.
    if model.layout.minimal_squashfs_file_name:
        directory_path = os.path.join(model.project.custom_disk_directory, model.layout.squashfs_directory)
        file_name = model.layout.minimal_squashfs_file_name
        link_name = model.layout.standard_squashfs_file_name
        _, _, signal_status = file_utilities.create_link(directory_path, file_name, link_name)
        if signal_status:
            # logger.log_value('Error. Unable to create link', f'{link_name} to {file_name}')
            message = 'Error. Unable to link to the standard Linux file system.'
            displayer.update_label('generate_page__create_squashfs_message', message, True)
            displayer.update_status('generate_page__create_squashfs', ERROR)
            return True  # (Error)
    '''
    ### TODO: TESTING
    # Create a link to minimal_squashfs_file_name from live_squashfs_file_name.
    if model.layout.minimal_squashfs_file_name:
        directory_path = os.path.join(model.project.custom_disk_directory, model.layout.squashfs_directory)
        file_name = model.layout.minimal_squashfs_file_name
        link_name = model.layout.live_squashfs_file_name
        _, _, signal_status = file_utilities.create_link(directory_path, file_name, link_name)
        if signal_status:
            # logger.log_value('Error. Unable to create link', f'{link_name} to {file_name}')
            message = 'Error. Unable to link to the standard Linux file system.'
            displayer.update_label('generate_page__create_squashfs_message', message, True)
            displayer.update_status('generate_page__create_squashfs', ERROR)
            return True  # (Error)
    '''
    '''
    ### TODO: TESTING
    # Create a link to minimal_squashfs_file_name from live_generic_squashfs_file_name.
    if model.layout.minimal_squashfs_file_name:
        directory_path = os.path.join(model.project.custom_disk_directory, model.layout.squashfs_directory)
        file_name = model.layout.minimal_squashfs_file_name
        link_name = model.layout.live_generic_squashfs_file_name
        _, _, signal_status = file_utilities.create_link(directory_path, file_name, link_name)
        if signal_status:
            # logger.log_value('Error. Unable to create link', f'{link_name} to {file_name}')
            message = 'Error. Unable to link to the standard Linux file system.'
            displayer.update_label('generate_page__create_squashfs_message', message, True)
            displayer.update_status('generate_page__create_squashfs', ERROR)
            return True  # (Error)
    '''

    message = 'Success.'
    displayer.update_label('generate_page__create_squashfs_message', message, False)
    displayer.update_status('generate_page__create_squashfs', OK)
    return False  # (No error)


def create_squashfs_TESTING_1():
    """
    This function does nothing.
    """

    logger.log_label('Create squashfs (Testing)')

    directory = model.layout.squashfs_directory

    if model.layout.minimal_squashfs_file_name:
        file_name = model.layout.minimal_squashfs_file_name
    else:
        file_name = model.layout.squashfs_file_name

    source_file_path = model.project.custom_root_directory
    logger.log_value('The source file path is', source_file_path)

    target_file_path = os.path.join(model.project.custom_disk_directory, directory, file_name)
    logger.log_value('The target file path is', target_file_path)

    message = 'Testing.'
    displayer.update_label('generate_page__create_squashfs_message', message, False)
    displayer.update_status('generate_page__create_squashfs', OK)
    return False  # (No error)


def create_squashfs_TESTING_2():
    """
    This function simply copies the original filesystem.squashfs file or
    the ubuntu-server-minimal.ubuntu-server.squashfs file.
    """

    logger.log_label('Create squashfs (Testing)')

    directory = model.layout.squashfs_directory

    if model.layout.minimal_squashfs_file_name:
        file_name = model.layout.minimal_squashfs_file_name
    else:
        file_name = model.layout.squashfs_file_name

    source_file_path = model.project.custom_root_directory
    logger.log_value('The source file path is', source_file_path)

    target_file_path = os.path.join(model.project.custom_disk_directory, directory, file_name)
    logger.log_value('The target file path is', target_file_path)

    # Copy the original filesystem.squashfs or
    # ubuntu-server-minimal.ubuntu-server.squashfs.
    file_utilities.copy_file(source_file_path, target_file_path)

    if not os.path.exists(target_file_path):
        message = f'Testing. Error. {file_name} already exists.'
        displayer.update_label('generate_page__create_squashfs_message', message, True)
        displayer.update_status('generate_page__create_squashfs', ERROR)
        return True  # (Error)

    message = 'Testing.'
    displayer.update_label('generate_page__create_squashfs_message', message, False)
    displayer.update_status('generate_page__create_squashfs', OK)
    return False  # (No error)


def create_squashfs_TESTING_3():
    """
    This function displays a progress from 0 to 1,000.
    """

    logger.log_label('Create squashfs (Testing)')

    total_files = 1000
    for file_number in range(0, 1000):
        percent = 100 * file_number / total_files
        displayer.update_progress_bar_percent('generate_page__create_squashfs_progress_bar', percent)
        displayer.update_progress_bar_text('generate_page__create_squashfs_progress_bar', f'Processing {file_number:n} of {total_files:n}')
        time.sleep(SLEEP_0500_MS)

    displayer.update_status('generate_page__create_squashfs', OK)
    return False  # (No error)


# ----------------------------------------------------------------------
# Update File System Size Functions
# ----------------------------------------------------------------------


def update_file_system_size():

    logger.log_label('Update the file system size')

    # The file system size files appear on various ISOs as follows:
    # • standard_size_file_name............ Desktop, Server
    # • minimal_size_file_name............. Desktop, Server
    # • live_size_file_name........... Desktop, Server
    # • live_generic_size_file_name... Server only
    # • size_file_name..................... Desktop, Server

    size_1_in_bytes = 0  # Customized file system size
    size_2_in_bytes = 0  # Live file system size
    size_3_in_bytes = 0  # Generic live file system size
    size_4_in_bytes = 0  # Total file system size

    # Calculate the customized file system size.
    try:
        # Calculate the size.
        # Pkexec is required.
        program = os.path.join(model.application.directory, 'commands', 'file-size')
        command = ['pkexec', program, model.project.custom_root_directory]
        result, exit_status, signal_status = execute_synchronous(command)
        # size_1_information = re.search(r'^(\d+)', result)
        # The following regex is a workaround for non-UTF8 encoded
        # scripts such as Cyrillic, because the result from the pkexec
        # processes is preceded with the error:
        # "GLib-CRITICAL g_variant_new_string assertion 'g_utf8_validate
        # (string, -1, NULL)' failed."
        # See https://github.com/PJ-Singh-001/Cubic/issues/420.
        escaped_path = re.escape(model.project.custom_root_directory)
        size_1_information = re.search(rf'(\d+)\s*{escaped_path}', result)
        size_1_in_bytes = int(size_1_information.group(1))
        size_1_in_mib = size_1_in_bytes / MIB
        size_1_in_gib = size_1_in_bytes / GIB
        logger.log_value('The customized Linux file system size is', f'{locale.format_string("%.2f", size_1_in_gib, True)} GiB ({size_1_in_bytes:n} bytes)')
    except InterruptException as exception:
        logger.log_value('Unable to get the customized file system size for', model.project.custom_root_directory)
        logger.log_value('The exception is', exception)
        message = 'Error. Unable to get the customized file system size.'
        displayer.update_label('generate_page__update_file_system_size_message', message, True)
        displayer.update_status('generate_page__update_file_system_size', ERROR)
        logger.log_value('Propagate exception', exception)
        raise exception
    except Exception as exception:
        logger.log_value('Unable to get the customized file system size for', model.project.custom_root_directory)
        logger.log_value('The exception is', exception)
        message = 'Error. Unable to get the customized file system size.'
        displayer.update_label('generate_page__update_file_system_size_message', message, True)
        displayer.update_status('generate_page__update_file_system_size', ERROR)
        logger.log_value('Do not propagate exception', exception)
        return True  # (Error)

    # Calculate the live file system size.
    if model.layout.live_size_file_name:
        try:
            # Calculate the size.
            # Pkexec is required.
            program = os.path.join(model.application.directory, 'commands', 'file-size')
            command = ['pkexec', program, model.project.custom_live_directory]
            result, exit_status, signal_status = execute_synchronous(command)
            # size_2_information = re.search(r'^(\d+)', result)
            # The following regex is a workaround for non-UTF8 encoded
            # scripts such as Cyrillic, because the result from the pkexec
            # processes is preceded with the error:
            # "GLib-CRITICAL g_variant_new_string assertion 'g_utf8_validate
            # (string, -1, NULL)' failed."
            # See https://github.com/PJ-Singh-001/Cubic/issues/420.
            escaped_path = re.escape(model.project.custom_live_directory)
            size_2_information = re.search(rf'(\d+)\s*{escaped_path}', result)
            size_2_in_bytes = int(size_2_information.group(1))
            size_2_in_mib = size_2_in_bytes / MIB
            size_2_in_gib = size_2_in_bytes / GIB
            logger.log_value('The live Linux file system size is', f'{locale.format_string("%.2f", size_2_in_gib, True)} GiB ({size_2_in_bytes:n} bytes)')
        except InterruptException as exception:
            logger.log_value('Unable to get the live file system size for', model.project.custom_live_directory)
            logger.log_value('The exception is', exception)
            message = 'Error. Unable to get the live file system size.'
            displayer.update_label('generate_page__update_file_system_size_message', message, True)
            displayer.update_status('generate_page__update_file_system_size', ERROR)
            logger.log_value('Propagate exception', exception)
            raise exception
        except Exception as exception:
            logger.log_value('Unable to get the live file system size for', model.project.custom_live_directory)
            logger.log_value('The exception is', exception)
            message = 'Error. Unable to get the live file system size.'
            displayer.update_label('generate_page__update_file_system_size_message', message, True)
            displayer.update_status('generate_page__update_file_system_size', ERROR)
            logger.log_value('Do not propagate exception', exception)
            return True  # (Error)

    # Calculate the generic live file system size.
    if model.layout.live_generic_size_file_name:
        file_path = os.path.join(model.project.custom_disk_directory, model.layout.squashfs_directory, model.layout.live_generic_size_file_name)
        size_3_in_bytes = int(file_utilities.read_file(file_path))
        size_3_in_mib = size_3_in_bytes / MIB
        size_3_in_gib = size_3_in_bytes / GIB
        logger.log_value('The generic live Linux file system size is', f'{locale.format_string("%.2f", size_3_in_gib, True)} GiB ({size_3_in_bytes:n} bytes)')

    # Calculate the total file system size.
    size_4_in_bytes = size_1_in_bytes + \
                      size_2_in_bytes + \
                      size_3_in_bytes
    size_4_in_mib = size_4_in_bytes / MIB
    size_4_in_gib = size_4_in_bytes / GIB
    model.file_system_size = size_4_in_bytes
    logger.log_value('The Linux file system size is', f'{locale.format_string("%.2f", size_4_in_gib, True)} GiB ({size_4_in_bytes:n} bytes)')
    if size_4_in_bytes > GIB:
        message = f' The Linux file system size is {locale.format_string("%.2f", size_4_in_gib, True)} GiB ({size_4_in_bytes:n} bytes).'
    else:
        message = f' The Linux file system size is {locale.format_string("%.2f", size_4_in_mib, True)} MiB ({size_4_in_bytes:n} bytes).'

    # Write the minimal file system size.
    if model.layout.minimal_size_file_name:
        try:
            file_path = os.path.join(model.project.custom_disk_directory, model.layout.squashfs_directory, model.layout.minimal_size_file_name)
            file_utilities.write_line(str(size_1_in_bytes), file_path)
        except InterruptException as exception:
            logger.log_value('Unable to write the minimal file system size in', file_path)
            logger.log_value('The exception is', exception)
            message = 'Error. Unable to save the minimal file system size.'
            displayer.update_label('generate_page__update_file_system_size_message', message, True)
            displayer.update_status('generate_page__update_file_system_size', ERROR)
            logger.log_value('Do not propagate exception', exception)
            raise exception
        except Exception as exception:
            logger.log_value('Unable to write the minimal file system size in', file_path)
            logger.log_value('The exception is', exception)
            message = 'Error. Unable to save the minimal file system size.'
            displayer.update_label('generate_page__update_file_system_size_message', message, True)
            displayer.update_status('generate_page__update_file_system_size', ERROR)
            logger.log_value('Do not propagate exception', exception)
            return True  # (Error)

    # Write the standard file system size.
    if model.layout.standard_size_file_name:

        # ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~
        # TODO:
        # Remove this *comment* in the future. [2024-08-10]
        #
        # In Cubic version 2024.02.86, minimal size is generated, and
        # standard size is copied from the original ISO.
        # In Cubic version 2024.08.87, minimal size is generated, and
        # standard size must be a link to this file.
        # Therefore, delete standard size, if it exists, and create the
        # link.
        # ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~

        # Create a link from standard_size_file_name to minimal_size_file_name.
        # Assume minimal_size_file_name exists.
        directory_path = os.path.join(model.project.custom_disk_directory, model.layout.squashfs_directory)
        file_name = model.layout.minimal_size_file_name
        link_name = model.layout.standard_size_file_name
        _, _, signal_status = file_utilities.create_link(directory_path, file_name, link_name)
        if signal_status:
            # logger.log_value('Error. Unable to create link', f'{link_name} to {file_name}')
            message = 'Error. Unable to link to the minimal file system size.'
            displayer.update_label('generate_page__update_file_system_size_message', message, True)
            displayer.update_status('generate_page__update_file_system_size', ERROR)
            return True  # (Error)

    # Write the total file system size.
    if model.layout.size_file_name:
        try:
            file_path = os.path.join(model.project.custom_disk_directory, model.layout.squashfs_directory, model.layout.size_file_name)
            file_utilities.write_line(str(size_4_in_bytes), file_path)
        except InterruptException as exception:
            logger.log_value('Unable to write file system size in', file_path)
            logger.log_value('The exception is', exception)
            message = 'Error. Unable to save file system size.'
            displayer.update_label('generate_page__update_file_system_size_message', message, True)
            displayer.update_status('generate_page__update_file_system_size', ERROR)
            logger.log_value('Propagate exception', exception)
            raise exception
        except Exception as exception:
            logger.log_value('Unable to write file system size in', file_path)
            logger.log_value('The exception is', exception)
            message = 'Error. Unable to save file system size.'
            displayer.update_label('generate_page__update_file_system_size_message', message, True)
            displayer.update_status('generate_page__update_file_system_size', ERROR)
            logger.log_value('Do not propagate exception', exception)
            return True  # (Error)

    displayer.update_label('generate_page__update_file_system_size_message', message, False)
    displayer.update_status('generate_page__update_file_system_size', OK)
    return False  # (No error)


# ----------------------------------------------------------------------
# Update Disk and Installer Information Functions
# ----------------------------------------------------------------------


def update_disk_and_installer_info():

    # Update the disk name.

    try:
        _update_disk_name()
    except InterruptException as exception:
        logger.log_value('Unable to update the disk name to', model.custom.iso_disk_name)
        message = 'Error. Unable to update the disk name.'
        displayer.update_label('generate_page__update_disk_and_installer_info_message', message, True)
        displayer.update_status('generate_page__update_disk_and_installer_info', ERROR)
        logger.log_value('Propagate exception', exception)
        raise exception
    except Exception as exception:
        logger.log_value('Unable to update the disk name to', model.custom.iso_disk_name)
        message = 'Error. Unable to update the disk name.'
        displayer.update_label('generate_page__update_disk_and_installer_info_message', message, True)
        displayer.update_status('generate_page__update_disk_and_installer_info', ERROR)
        logger.log_value('Do not propagate exception', exception)
        return True  # (Error)

    # Update the disk information.

    try:
        _update_disk_info()
    except InterruptException as exception:
        logger.log_value('Unable to update the disk name to', model.custom.iso_disk_name)
        message = 'Error. Unable to update the disk name.'
        displayer.update_label('generate_page__update_disk_and_installer_info_message', message, True)
        displayer.update_status('generate_page__update_disk_and_installer_info', ERROR)
        logger.log_value('Propagate exception', exception)
        raise exception
    except Exception as exception:
        logger.log_value('Unable to update the disk name to', model.custom.iso_disk_name)
        message = 'Error. Unable to update the disk name.'
        displayer.update_label('generate_page__update_disk_and_installer_info_message', message, True)
        displayer.update_status('generate_page__update_disk_and_installer_info', ERROR)
        logger.log_value('Do not propagate exception', exception)
        return True  # (Error)

    # Automatically correct the custom volume id to match the live root
    # device label referenced by the boot configurations (Fedora
    # family). This is best-effort; the disk image is generated even
    # when the correction fails.

    try:
        _auto_correct_live_root_label()
    except Exception as exception:
        logger.log_value('Warning. Unable to correct the live root device label', exception)
        logger.log_value('Do not propagate exception', exception)

    # Correct the live media boot parameters (SELinux enforcement and
    # the media check).

    is_error = _correct_live_boot_parameters()
    if is_error: return is_error

    # Correct the SELinux boot parameters and remove the media check
    # boot parameter (Fedora family). These are best-effort; the disk
    # image is generated even when the corrections fail.

    try:
        _correct_selinux_boot_parameters()
    except Exception as exception:
        logger.log_value('Warning. Unable to correct the SELinux boot parameters', exception)
        logger.log_value('Do not propagate exception', exception)

    try:
        _remove_media_check_boot_parameter()
    except Exception as exception:
        logger.log_value('Warning. Unable to remove the media check boot parameter', exception)
        logger.log_value('Do not propagate exception', exception)

    # Update the install sources file.

    try:
        _update_install_sources_file()
    except InterruptException as exception:
        logger.log_value('Unable to update the install sources in', model.layout.install_sources_file_name)
        message = 'Error. Unable to update the install sources.'
        displayer.update_label('generate_page__update_disk_and_installer_info_message', message, True)
        displayer.update_status('generate_page__update_disk_and_installer_info', ERROR)
        logger.log_value('Propagate exception', exception)
        raise exception
    except Exception as exception:
        logger.log_value('Unable to update the install sources to', model.layout.install_sources_file_name)
        message = 'Error. Unable to update the install sources.'
        displayer.update_label('generate_page__update_disk_and_installer_info_message', message, True)
        displayer.update_status('generate_page__update_disk_and_installer_info', ERROR)
        logger.log_value('Do not propagate exception', exception)
        return True  # (Error)

    message = 'Success.'
    displayer.update_label('generate_page__update_disk_and_installer_info_message', message, False)
    displayer.update_status('generate_page__update_disk_and_installer_info', OK)
    return False  # (No error)


def _update_disk_name():
    """
    Raises exception.
    """

    # The README.diskdefines file is a Debian family concept. Fedora
    # family disks (Fedora, CentOS Stream, RHEL, etc.) do not use it.
    if model.project.distro_family == 'fedora':
        logger.log_label('Update the disk name')
        logger.log_value('Skip. Not applicable for the distribution family', model.project.distro_family)
        return

    logger.log_label('Update the disk name')

    file_path = os.path.join(model.project.custom_disk_directory, 'README.diskdefines')

    # Read the original file if it exists.
    lines = []
    if os.path.isfile(file_path):
        logger.log_value('The existing file will be updated', file_path)
        lines = file_utilities.read_lines(file_path)
    else:
        logger.log_value('A new file will be created', file_path)

    # Create the new lines.

    # Create the new disk name line.
    # Examples:
    # • #define DISKNAME  Ubuntu 8.04.4 "Hardy Heron" - Release amd64
    # • #define DISKNAME  Ubuntu 14.04.6 LTS "Trusty Tahr" - Release i386
    # • #define DISKNAME  Ubuntu 14.04.6 2026.07.12 LTS "Custom Trusty Tahr"
    # • #define DISKNAME  Ubuntu 26.04.0 2026.06.27 amd64 "Custom Resolute Raccoon"
    disk_name_line = f'#define DISKNAME  {model.custom.iso_disk_name}'

    # Create the new disk note.
    # Examples:
    # • #define DISKNOTE  Generated using Cubic version 2026.06.105 on 2026-07-12 16:40 based on ubuntu-14.04.6-desktop-amd64.iso
    # • #define DISKNOTE  Generated using Cubic version 2026.06.105 on 2026-06-30 19:32 based on ubuntu-26.04-desktop-amd64.iso
    display_version = constructor.get_display_version(model.application.cubic_version)
    # Use the modify date from the model.
    disk_note_line = f'#define DISKNOTE  Generated using Cubic version {display_version} on {model.project.modify_date} based on {model.original.iso_file_name}'

    # Get the architecture of the host, since the architecture of the
    # iso being customized must match the architecture of the host.
    architecture = constructor.get_architecture()
    if not architecture:
        architecture = 'amd64'  # Assume "amd64" is the default.
        logger.log_value('Error', f'Unable to get the architecture; assume {architecture} architecture.')

    # Create the new architecture #1 line.
    # Examples:
    # • #define ARCH  i386
    # • #define ARCH  amd64
    arch_1_line = f'#define ARCH  {architecture}'

    # Create the new architecture #2 line.
    # Examples:
    # • #define ARCHi386  1
    # • #define ARCHamd64  1
    arch_2_line = f'#define ARCH{architecture}  1'

    # Add new lines.
    new_lines = []

    # Add disk name as the 1st line.
    new_lines.append(disk_name_line)
    logger.log_value('Update disk name', disk_name_line)

    # Add disk note as the 2nd line.
    new_lines.append(disk_note_line)
    logger.log_value('Update disk note', disk_note_line)

    # Add architecture 1 as the 3rd line.
    new_lines.append(arch_1_line)
    logger.log_value('Update architecture 1', arch_1_line)

    # Add architecture 2 as the 4th line.
    new_lines.append(arch_2_line)
    logger.log_value('Update architecture 2', arch_2_line)

    # Append remaining lines.
    for line in lines:
        if 'DISKNAME' in line:
            # Exclude the original disk name line, since the new line
            # was already added.
            pass
        elif 'DISKNOTE' in line:
            # Exclude the original disk note line, since the new line
            # was already added.
            pass
        elif 'ARCH' in line:
            # Exclude the original architecture 1 line and the original
            # architecture 2 line, since the new lines was already added.
            pass
        # elif re.search(r'ARCH\s+', line):
        #     Exclude the original architecture 1 line, since the new
        #     line was already added.
        # elif re.search(r'ARCH\S+', line):
        #     Exclude the original architecture 2 line, since the new
        #     line was already added.
        else:
            # Retain the existing line.
            new_lines.append(line.strip())

    # Create a new README.diskdefines file.
    file_utilities.write_lines(new_lines, file_path)


def _update_disk_info():
    """
    Raises exception.
    """

    # The .disk/info file is a Debian family concept (it is required by
    # Casper). Fedora family disks (Fedora, CentOS Stream, RHEL, etc.) do not use
    # it.
    if model.project.distro_family == 'fedora':
        logger.log_label('Update the disk information')
        logger.log_value('Skip. Not applicable for the distribution family', model.project.distro_family)
        return

    logger.log_label('Update the disk information')

    # Use the modify date from the model.
    time_stamp = constructor.reformat_time_stamp(model.project.modify_date, TIME_STAMP_FORMAT_YYYYMMDD)
    line = f'{model.custom.iso_disk_name} ({time_stamp})'
    logger.log_value('The custom disk image name and release date are', line)
    file_path = os.path.join(model.project.custom_disk_directory, '.disk', 'info')
    file_utilities.write_line(line, file_path, True)


def _auto_correct_live_root_label():
    """
    Automatically correct the custom volume id so that it matches the
    live root device label referenced by the boot configurations.

    Disks that boot through a live root locate that device by its volume
    label (root=live:CDLABEL=... or root=live:LABEL=..., handled by the
    dracut dmsquash-live module). This includes Fedora family disks and
    dracut-based Debian family disks.
    The label is part of the boot contract of the disk image: the
    references also exist inside the configuration embedded in the EFI
    system partition image (images/efiboot.img), which can not be
    rewritten by this application. Therefore, instead of rewriting the
    boot configurations, the custom volume id is corrected to match the
    label that the boot configurations actually reference (xorriso
    writes this value into the ISO9660 primary volume descriptor,
    option -V).

    The files of the original disk image (already copied to the custom
    disk directory) are scanned for label references, and the most
    frequently referenced label value is used. If no label reference is
    found, the custom volume id is left unchanged.

    Returns:
    : None

    Raises:
    : Exception
        The exception that occurred.
    """

    logger.log_label('Correct the live root device label')

    # Only disks that boot through a live root locate it by volume label.
    if not _disk_uses_dracut_live_root():
        logger.log_value('Skip. The boot configurations do not use a live root device')
        return

    # Scan the configurations of the custom disk for live root device
    # label references.
    label_references = {}
    for root_directory in ('boot', 'EFI', 'isolinux', 'images'):
        directory_path = os.path.join(model.project.custom_disk_directory, root_directory)
        if not os.path.isdir(directory_path): continue
        for dir_path, dir_names, file_names in os.walk(directory_path):
            for file_name in file_names:
                if not file_name.endswith(('.cfg', '.conf')): continue
                file_path = os.path.join(dir_path, file_name)
                try:
                    text = file_utilities.read_file(file_path, errors='ignore')
                except Exception as exception:
                    logger.log_value('Warning. Unable to read', file_path)
                    continue
                for match in re.finditer(r'root=live:(?:CD)?LABEL=([A-Za-z0-9._:+-]+)', text):
                    label = match.group(1)
                    label_references[label] = label_references.get(label, 0) + 1
                    logger.log_value('Found a live root device label reference', f'{label} in {os.path.relpath(file_path, model.project.custom_disk_directory)}')

    if not label_references:
        logger.log_value('Skip. The boot configurations do not reference a live root device label', model.custom.iso_volume_id)
        return

    # Use the most frequently referenced label.
    from collections import Counter
    config_label, reference_count = Counter(label_references).most_common(1)[0]
    logger.log_value('The live root device label to use', f'{config_label} ({reference_count} reference(s))')
    if len(label_references) > 1:
        logger.log_value('Warning. The boot configurations reference multiple labels', list(label_references))

    # Truncate to the ISO9660 volume id length written by xorriso.
    config_label = config_label[:32]

    if model.custom.iso_volume_id != config_label:
        logger.log_value('The custom volume id was automatically corrected to match the boot configurations', f'{model.custom.iso_volume_id} to {config_label}')
        model.custom.iso_volume_id = config_label
    else:
        logger.log_value('The custom volume id already matches the boot configuration label', config_label)


def _correct_live_boot_parameters():
    """
    Correct the live media boot parameters for the distribution family
    (SELinux enforcement and the media check). The corrections are
    best-effort; a failure is logged and does not stop the generation
    of the disk image.

    Returns:
    is_error : bool
        Always False (the corrections are best-effort).
    """

    try:
        _correct_selinux_boot_parameters()
    except Exception as exception:
        logger.log_value('Warning. Unable to correct the SELinux boot parameters', exception)
        logger.log_value('Do not propagate exception', exception)

    try:
        _remove_media_check_boot_parameter()
    except Exception as exception:
        logger.log_value('Warning. Unable to remove the media check boot parameter', exception)
        logger.log_value('Do not propagate exception', exception)

    return False


def _for_each_boot_configuration_file():
    """
    Iterate the configuration files of the custom disk.

    Yields the path and the content of each configuration file (a file
    with the ".cfg" or ".conf" extension) located in the boot
    directories (boot, EFI, isolinux, images) of the custom disk.

    Arguments:
    : None

    Yields:
    file_path : str
        The full path of the configuration file.
    text : str
        The content of the configuration file.
    """

    for root_directory in ('boot', 'EFI', 'isolinux', 'images'):
        directory_path = os.path.join(model.project.custom_disk_directory, root_directory)
        if not os.path.isdir(directory_path): continue
        for dir_path, dir_names, file_names in os.walk(directory_path):
            for file_name in file_names:
                if not file_name.endswith(('.cfg', '.conf')): continue
                file_path = os.path.join(dir_path, file_name)
                try:
                    text = file_utilities.read_file(file_path, errors='ignore')
                except Exception as exception:
                    logger.log_value('Warning. Unable to read', file_path)
                    logger.log_value('The exception is', exception)
                    continue
                yield file_path, text


def _write_boot_configuration_file_updates(file_path, original_text, updated_text):
    """
    Write the updated content to a configuration file, if the content
    changed.

    Arguments:
    file_path : str
        The full path of the configuration file.
    original_text : str
        The original content of the configuration file.
    updated_text : str
        The updated content of the configuration file.

    Returns:
    is_updated : bool
        True if the file was updated, otherwise False.
    """

    if updated_text == original_text: return False

    logger.log_value('Updated the boot configuration', os.path.relpath(file_path, model.project.custom_disk_directory))

    with open(file_path, 'w', encoding='utf-8', errors='ignore') as file:
        file.write(updated_text)

    return True


def _correct_selinux_boot_parameters():
    """
    Correct the SELinux boot parameters (Fedora family only).

    Fedora family disks (Fedora, CentOS Stream, RHEL, etc.) run SELinux, which
    relies on the security labels ("security.selinux" extended
    attributes) of the files of the Linux file system. When the
    customized Linux file system is repacked on a host system that
    does not support these extended attributes (Ubuntu disables
    SELinux, and the extraction tools can not read or write the
    attribute of the "security" namespace), the labels of the files
    copied into the staging area / the custom root directory are lost.

    A Linux file system with missing or invalid security labels, which
    is booted with SELinux enabled, causes the initialization process
    (systemd in the initial RAM disk) to flood the kernel log with
    "Permission denied" messages when it attempts to set the security
    context for the device and runtime directories
    ("/dev/tty[0-9]+", "/run", ...), which finally fails with "Failed
    to allocate manager object", and the boot stops.

    Adding the "enforcing=0" boot parameter to the kernel command line
    disables SELinux enforcement at boot, which is the standard
    workaround used by the live media remaster tools (such as repopk)
    for this situation. The live media customization does not depend
    on SELinux enforcement, and the installer (Anaconda with Kickstart)
    relabels the target file system during the installation.

    This operation is idempotent: the parameter is added only when it
    is not already present, and it is added only to the kernel command
    lines ("linux", "linuxefi", "kernel", "append") that reference the
    live root device ("root=live:").

    Returns:
    : None

    Raises:
    : Exception
        The exception that occurred.
    """

    logger.log_label('Correct the SELinux boot parameters')

    # Only Fedora family disks run SELinux. Debian family disks do not
    # enable SELinux by default.
    if model.project.distro_family != 'fedora':
        logger.log_value('Skip. Not applicable for the distribution family', model.project.distro_family)
        return

    number_of_files_updated = 0
    number_of_lines_updated = 0
    for file_path, text in _for_each_boot_configuration_file():
        updated_lines = []
        for line in text.splitlines(keepends=True):
            # Only the kernel command lines support boot parameters.
            line_is_kernel_command = bool(re.match(r'^\s*(?:linux(?:16|efi)?|kernel|append)\b', line.lower()))
            if line_is_kernel_command and 'root=live:' in line:
                # Do not add the parameter if the command line already
                # controls SELinux.
                if not re.search(r'(?i)(?:\benforcing\b|\bselinux\b)', line):
                    line_without_ending = line.rstrip('\n')
                    line_ending = line[len(line_without_ending):]
                    line = f'{line_without_ending} enforcing=0{line_ending}'
                    number_of_lines_updated += 1
                    logger.log_value('Added enforcing=0', line.strip())
            updated_lines.append(line)
        if _write_boot_configuration_file_updates(file_path, text, ''.join(updated_lines)):
            number_of_files_updated += 1

    logger.log_value('The number of boot configuration files updated', number_of_files_updated)
    logger.log_value('The number of kernel command lines updated', number_of_lines_updated)


def _remove_media_check_boot_parameter():
    """
    Remove the media check boot parameter (Fedora family only).

    Fedora family disks boot the "Test this media" entry by default
    (the "rd.live.check" parameter requests an integrity check of the
    disk image against the MD5 checksum embedded in the original disk
    image). The embedded checksum is neither updated nor reproducible
    for a customized disk image, and xorriso does not recreate this
    checksum area when the customized disk image is generated
    ("The media check is complete, the result is: NA", followed by
    "Media check failed! We do not recommend using this medium. System
    will halt in 12 hours").

    Removing this parameter prevents the misleading failure message
    and the scheduled halt. The menu entry remains selectable, and it
    starts the live system without the media check.

    This operation is idempotent: the parameter is removed only when
    it is present.

    Returns:
    : None

    Raises:
    : Exception
        The exception that occurred.
    """

    logger.log_label('Remove the media check boot parameter')

    # Only Fedora family disks use the "rd.live.check" boot parameter.
    if model.project.distro_family != 'fedora':
        logger.log_value('Skip. Not applicable for the distribution family', model.project.distro_family)
        return

    number_of_files_updated = 0
    number_of_lines_updated = 0
    for file_path, text in _for_each_boot_configuration_file():
        if 'rd.live.check' not in text: continue
        updated_lines = []
        for line in text.splitlines(keepends=True):
            updated_line = re.sub(r'\s*rd\.live\.check\b', '', line)
            if updated_line != line:
                number_of_lines_updated += 1
                logger.log_value('Removed rd.live.check', updated_line.strip())
            updated_lines.append(updated_line)
        if _write_boot_configuration_file_updates(file_path, text, ''.join(updated_lines)):
            number_of_files_updated += 1

    logger.log_value('The number of boot configuration files updated', number_of_files_updated)
    logger.log_value('The number of kernel command lines updated', number_of_lines_updated)


def _update_install_sources_file():
    """
    Update the install sources yaml file. Set the minimal install as
    default.

    Returns:
    : None

    Raises:
    : Exception
        The exception that occurred.
    """

    if model.layout.install_sources_file_name:

        logger.log_label('Update the install sources configuration')

        file_path = os.path.join(model.project.custom_disk_directory, model.layout.squashfs_directory, model.layout.install_sources_file_name)
        logger.log_value('File path', file_path)

        yaml_list = file_utilities.read_yaml_file(file_path)
        logger.log_value('Current configuration', yaml_list)

        # Make the minimal squashfs file default. Do not use the
        # standard squashfs file because it does not work for the
        # installer.
        yaml_list = _update_install_sources_yaml(yaml_list, model.layout.minimal_squashfs_file_name)
        logger.log_value('Updated configuration', yaml_list)

        # ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~
        # Note: Remember to exclude the backup file from md5sum.txt in
        #       the update_checksums() function.
        # ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~

        # Backup the original file.
        if not os.path.exists(f'{file_path}.original'):
            file_utilities.copy_file(file_path, f'{file_path}.original')

        # Save the file.
        file_utilities.save_yaml_file(yaml_list, file_path)


def _update_install_sources_yaml(yaml_items, path):
    """
    Create a new yaml configuration using information from the supplied
    configuration and using values from this project.
    
    Update the following values:
    • default - Set to true
    • description - Use the custom ISO release name
    • locale support - Change to none
    • name - Use the custom ISO volume ID
    • size - Use the calculated file system size

    Here is an example configuration (Ubuntu 24.04):
      - default: true
        description:
          en: Custom Noble Numbat
        id: ubuntu-server-minimal
        locale_support: none
        name:
          en: Ubuntu-Server 24.04.0 2024.08.09
        path: ubuntu-server-minimal.squashfs
        size: 2430492672
        type: fsimage
        variant: server

    Here is an example configuration (Ubuntu 25.04):
      kernel:
        default: linux-generic-hwe-24.04
      sources:
      - default: true
        description:
          en: Custom Noble Numbat
        id: ubuntu-server-minimal
        locale_support: none
        name:
          en: Ubuntu-Server 24.04.0 2024.08.09
        path: ubuntu-server-minimal.squashfs
        size: 2430492672
        type: fsimage
        variant: server
      version: 2

    Arguments:
    yaml_items : list or dict
        A list or dict representing the supplied yaml.
        Prior to Ubuntu 25.04 the yaml is a list of "default" dictionaries.
        In Ubuntu 25.04+, the yaml is a dictionary, and the list of "default"
        dictionaries are under the "sources" key.
    path : str
        Used to select the section from the supplied yaml configuration
        that will be used as the basis of the new configuration.

    Returns:
    new_yaml_list: list of dict
        The updated yam configuration.

    Raises:
    : Exception
        The exception that occurred.
    """

    # Get the list of "defaults" from the yaml.
    # Prior to Ubuntu 25.04 the yaml is a list of "default" dictionaries.
    # In Ubuntu 25.04+, the yaml is a dictionary, and the list of "default"
    # dictionaries are under the "sources" key.
    yaml_list = yaml_items['sources'] if isinstance(yaml_items, dict) else yaml_items

    # Select the section from the supplied yaml configuration with the desired
    # path (ex.'minimal.squashfs').
    ### TODO: Handle situation where yaml_dict = None
    yaml_dict = next((yaml_dict for yaml_dict in yaml_list if yaml_dict['path'] == path), None)

    # Create a new dictionary using some custom values and some values from the
    # original yaml.
    new_yaml_dict = {}
    new_yaml_dict['default'] = True
    # new_yaml_dict['description'] = yaml_dict['description']
    new_yaml_dict['description'] = {'en': model.custom.iso_release_name}
    new_yaml_dict['id'] = yaml_dict['id']
    # new_yaml_dict['locale_support'] = yaml_dict['locale_support']
    new_yaml_dict['locale_support'] = 'none'  # 'locale-only'
    # new_yaml_dict['name'] = yaml_dict['name']
    new_yaml_dict['name'] = {'en': model.custom.iso_volume_id}
    new_yaml_dict['path'] = yaml_dict['path']
    # new_yaml_dict['size'] = yaml_dict['size']
    new_yaml_dict['size'] = model.file_system_size
    new_yaml_dict['type'] = yaml_dict['type']
    new_yaml_dict['variant'] = yaml_dict['variant']

    # Create a new list containing one element, the new dictionary.
    new_yaml_list = [new_yaml_dict]

    return new_yaml_list


# ----------------------------------------------------------------------
# Update Checksums Functions
# ----------------------------------------------------------------------


# TODO: This doesn't use a pexpect process.
#       How do we kill/stop this when back, or quit are clicked?
#       Do we use a flag and/or break in all loops?
def update_checksums():

    # TODO: Should os.path.realpath should be used for?...
    #       1. checksums_file_path
    #       2. exclude_paths

    logger.log_label('Update checksums')

    # Show % in progress by setting text to None.
    displayer.update_progress_bar_text('generate_page__update_checksums_progress_bar', None)

    checksums_file_path = os.path.join(model.project.custom_disk_directory, 'md5sum.txt')
    start_path = model.project.custom_disk_directory

    #
    # Identify file paths to exclude from the checksums.
    #

    exclude_paths = []

    # Exclude the checksums file.
    exclude_paths.append(checksums_file_path)

    # Exclude the eltorito boot image and the boot catalog.

    template = constructor.decode(model.status.iso_template)

    # Exclude the eltorito boot image file path (if it exists).
    result = re.search(r"-b '(.*?)'", template)
    if result:
        file_path = result.group(1).strip(os.path.sep)
        file_path = os.path.join(model.project.custom_disk_directory, file_path)
        exclude_paths.append(file_path)

    # Exclude the boot catalog file path (if it exists).
    result = re.search(r"-c '(.*?)'", template)
    if result:
        file_path = result.group(1).strip(os.path.sep)
        file_path = os.path.join(model.project.custom_disk_directory, file_path)
        exclude_paths.append(file_path)

    # Exclude the minimal remove file if the minimal install option was
    # not selected.
    # Exclude file paths must be full file paths.
    if model.layout.minimal_remove_file_name and not model.options.has_minimal_install:
        # Exclude the filesystem.manifest-minimal-remove.
        file_path = os.path.join(                \
            model.project.custom_disk_directory, \
            model.layout.squashfs_directory,     \
            model.layout.minimal_remove_file_name)
        exclude_paths.append(file_path)

    # Exclude the install sources backup file if present.
    if model.layout.install_sources_file_name:
        file_path = os.path.join(                                 \
            model.project.custom_disk_directory,                  \
            model.layout.squashfs_directory,                      \
            f'{model.layout.install_sources_file_name}.original')
        exclude_paths.append(file_path)

    logger.log_value('Exclude files from the checksum', exclude_paths)

    #
    # Get file paths to include in the checksums.
    #

    file_paths = file_utilities.get_relative_file_paths(start_path, exclude_paths)
    file_paths.sort(key=lambda file_path: file_path.lower())

    total_files = len(file_paths)
    if total_files == 0:
        logger.log_value('Unable to update checksums. No files found in', checksums_file_path)
        message = 'Error. Unable to calculate checksums.'
        displayer.update_label('generate_page__update_checksums_message', message, True)
        displayer.update_status('generate_page__update_checksums', ERROR)
        return True  # (Error)

    #
    # Update checksums and display progress.
    #

    # https://docs.python.org/3/library/functions.html#open
    #
    # r   Open text file for reading. The stream is positioned at the
    #     beginning of the file.
    #
    # r+  Open for reading and writing. The stream is positioned at the
    #     beginning of the file.
    #
    # w   Truncate file to zero length or create text file for writing.
    #     The stream is positioned at the beginning of the file.
    #
    # w+  Open for reading and writing. The file is created if it does
    #     not exist, otherwise it is truncated. The stream is positioned
    #     at the beginning of the file.
    #
    # a   Open for writing. The file is created if it does not exist.
    #     The stream is positioned at the end of the file.  Subsequent
    #     writes to the file will always end up at the then current end
    #     of file, irrespective of any intervening fseek(3) or similar.
    #
    # a+  Open for reading and writing. The file is created if it does
    #     not exist. The stream is positioned at the end of the file.
    #     Subsequent writes to the file will always end up at the then
    #     current end of file, irrespective of any intervening fseek(3)
    #     or similar.

    try:
        logger.log_value('Write to file', checksums_file_path)
        line_separator = ''
        with open(checksums_file_path, 'w') as file:
            for file_number, file_path in enumerate(file_paths, start=1):
                displayer.update_progress_bar_text(
                    'generate_page__update_checksums_progress_bar',
                    f'Calculating checksum for file {file_number:n} of {total_files:n}')
                try:
                    checksum, file_path = file_utilities.calculate_md5_hash(file_path, start_path)
                    if checksum:
                        file.write(f'{line_separator}{checksum}  ./{file_path}')
                        line_separator = os.linesep
                except FileNotFoundError as exception:
                    logger.log_value('Skipping file', file_path)
                percent = 100 * file_number / total_files
                displayer.update_progress_bar_percent('generate_page__update_checksums_progress_bar', percent)
    except InterruptException as exception:
        logger.log_value('Error', 'Unable to update checksums')
        logger.log_value('The exception is', exception)
        if any(re.findall(r'exceeds free space|No space left|out of space', str(exception), re.IGNORECASE)):
            message = 'Error. Not enough space on the disk.'
        else:
            message = 'Error. Unable to calculate checksums.'
        displayer.update_label('generate_page__update_checksums_message', message, True)
        displayer.update_status('generate_page__update_checksums', ERROR)
        logger.log_value('Propagate exception', exception)
        raise exception
    except Exception as exception:
        logger.log_value('Error', 'Unable to update checksums')
        logger.log_value('The exception is', exception)
        if any(re.findall(r'exceeds free space|No space left|out of space', str(exception), re.IGNORECASE)):
            message = 'Error. Not enough space on the disk.'
        else:
            message = 'Error. Unable to calculate checksums.'
        displayer.update_label('generate_page__update_checksums_message', message, True)
        displayer.update_status('generate_page__update_checksums', ERROR)
        logger.log_value('Do not propagate exception', exception)
        return True  # (Error)

    logger.log_value('Calculated checksums for', f'{total_files} files')
    displayer.update_progress_bar_text('generate_page__update_checksums_progress_bar', '100%')
    message = f'Calculated checksums for {total_files} files.'
    displayer.update_label('generate_page__update_checksums_message', message, False)
    displayer.update_status('generate_page__update_checksums', OK)
    return False  # (No error)


# ----------------------------------------------------------------------
# Check Disk Size Functions
# ----------------------------------------------------------------------


def check_custom_disk_directory_size():

    logger.log_label('Get the custom disk directory size')

    # It is not necessary to initialize these values because they are
    # not used if there is an exception.
    size_in_bytes = 0
    size_in_mib = 0
    size_in_gib = 0

    try:
        # Pkexec is not required.
        program = os.path.join(model.application.directory, 'commands', 'file-size')
        command = ['pkexec', program, model.project.custom_disk_directory]
        result, exit_status, signal_status = execute_synchronous(command)
        # size_information = re.search(r'^(\d+)', result)
        # The following regex is a workaround for non-UTF8 encoded
        # scripts such as Cyrillic, because the result from the pkexec
        # processes is preceded with the error:
        # "GLib-CRITICAL g_variant_new_string assertion 'g_utf8_validate
        # (string, -1, NULL)' failed."
        # See https://github.com/PJ-Singh-001/Cubic/issues/420.
        escaped_path = re.escape(model.project.custom_disk_directory)
        size_information = re.search(rf'(\d+)\s*{escaped_path}', result)
        size_in_bytes = int(size_information.group(1))
        size_in_mib = size_in_bytes / MIB
        size_in_gib = size_in_bytes / GIB
    except InterruptException as exception:
        logger.log_value('Unable to get the total size', model.project.custom_disk_directory)
        logger.log_value('The exception is', exception)
        message = 'Error. Unable to get the total size.'
        displayer.update_label('generate_page__check_custom_disk_size_message', message, True)
        displayer.update_status('generate_page__check_custom_disk_size', ERROR)
        logger.log_value('Propagate exception', exception)
        raise exception
    except Exception as exception:
        logger.log_value('Unable to get the total size', model.project.custom_disk_directory)
        logger.log_value('The exception is', exception)
        message = 'Error. Unable to get the total size.'
        displayer.update_label('generate_page__check_custom_disk_size_message', message, True)
        displayer.update_status('generate_page__check_custom_disk_size', ERROR)
        logger.log_value('Do not propagate exception', exception)
        return True  # (Error)

    logger.log_value('The total size is', f'{locale.format_string("%.2f", size_in_gib, True)} GiB ({size_in_bytes:n} bytes)')

    logger.log_value('The maximum size limit for all files on the disk is', f'{MAXIMUM_DISK_SIZE_GIB:.2f} GiB ({MAXIMUM_DISK_SIZE_BYTES:n} bytes)')
    if size_in_bytes > MAXIMUM_DISK_SIZE_BYTES:
        logger.log_value('Error', 'The total size exceeds the maximum size')
        message = (
            f'The the custom disk directory size is {locale.format_string("%.2f", size_in_gib, True)} GiB ({size_in_bytes:n} bytes).{os.linesep}'
            f'This is larger than the {MAXIMUM_DISK_SIZE_GIB:.2f} GiB ({MAXIMUM_DISK_SIZE_BYTES:n} bytes) limit.{os.linesep}'
            f'Click the Back button, and reduce the size of the Linux file system.')
        displayer.update_label('generate_page__check_custom_disk_size_message', message, True)
        displayer.update_status('generate_page__check_custom_disk_size', ERROR)
        return True  # (Error)

    if size_in_bytes > GIB:
        message = f'The total size of all files is {locale.format_string("%.2f", size_in_gib, True)} GiB ({size_in_bytes:n} bytes).'
    else:
        message = f'The total size of all files is {locale.format_string("%.2f", size_in_mib, True)} MiB ({size_in_bytes:n} bytes).'
    displayer.update_label('generate_page__check_custom_disk_size_message', message, False)
    displayer.update_status('generate_page__check_custom_disk_size', OK)
    return False  # (No error)


# ----------------------------------------------------------------------
# Create Disk Image Functions
# ----------------------------------------------------------------------
'''
https://askubuntu.com/questions/1289400/remaster-installation-image-for-ubuntu-20-10
https://unix.stackexchange.com/users/135084/thomas-schmitt
https://stackoverflow.com/questions/60731231/xorriso-boot-catalog-and-eltorito-catalog-not-working
https://askubuntu.com/questions/457528/how-do-i-create-an-efi-bootable-iso-of-a-customized-version-of-ubuntu

1. Exclude every folder under boot/grub
2. Exclude the entire EFI folder
3. Exclude the file boot.catalog
'''


def create_iso_image():

    #
    # Create disk image.
    #

    logger.log_label('Create disk image')

    # Get the correct xorriso command.
    command = _get_xorriso_command()

    # Show % in progress by setting text to None.
    # displayer.update_progress_bar_text('generate_page__create_iso_image_progress_bar', None)
    displayer.update_progress_bar_text('generate_page__create_iso_image_progress_bar', f'0.0{GAP}%')

    # The progress callback function.
    def progress_callback(percent):
        displayer.update_progress_bar_percent('generate_page__create_iso_image_progress_bar', percent)
        displayer.update_progress_bar_text('generate_page__create_iso_image_progress_bar', f'{locale.format_string("%.1f", percent, True)}{GAP}%')
        if percent % 10 == 0:
            logger.log_value('Completed', f'{percent:n}%')

    try:
        track_progress(command, progress_callback, working_directory=model.project.custom_disk_directory)
    except InterruptException as exception:
        if 'exceeds free space on media' in str(exception):
            message = 'Error. Not enough space on the disk.'
        else:
            message = 'Error. Unable to create the customized disk image.'
        displayer.update_label('generate_page__create_iso_image_message', message, True)
        displayer.update_status('generate_page__create_iso_image', ERROR)
        logger.log_value('Propagate exception', exception)
        raise exception
    except Exception as exception:
        if 'exceeds free space on media' in str(exception):
            message = 'Error. Not enough space on the disk.'
        else:
            message = 'Error. Unable to create the customized disk image.'
        displayer.update_label('generate_page__create_iso_image_message', message, True)
        displayer.update_status('generate_page__create_iso_image', ERROR)
        logger.log_value('Do not propagate exception', exception)
        return True  # (Error)

    #
    # Implant the media check MD5 checksum (Fedora family).
    #

    # Fedora family disks (Fedora, CentOS Stream, RHEL, etc.) boot from a "Test
    # this media" boot entry by default (rd.live.check), which
    # validates the disk image using an embedded MD5 checksum
    # (implanted by implantisomd5 from the isomd5sum package). The
    # checksum must be recalculated after the customized disk image is
    # created, otherwise the media check fails and the system halts.
    if model.project.distro_family == 'fedora':
        logger.log_label('Implant the media check MD5 checksum')
        iso_file_path_for_md5 = os.path.join(model.custom.iso_directory, model.custom.iso_file_name)
        displayer.update_label('generate_page__create_iso_image_message', 'Implanting the media check MD5 checksum...', False)
        command = f'implantisomd5 "{iso_file_path_for_md5}"'
        result, exit_status, signal_status = execute_synchronous(command)
        logger.log_value('The result is', result)
        logger.log_value('The exit status, signal status is', f'{exit_status}, {signal_status}')
        if exit_status or signal_status:
            message = 'Warning. Unable to implant the media check MD5 checksum (the isomd5sum package may not be installed). The "Test this media" boot entry will fail.'
            displayer.update_label('generate_page__create_iso_image_message', message, True)
        else:
            # The disk image size is measured below, after the
            # checksum is implanted.
            message = 'Implanted the media check MD5 checksum.'
            displayer.update_label('generate_page__create_iso_image_message', message, False)
        time.sleep(SLEEP_0500_MS)

    #
    # Get the size.
    #

    logger.log_label('Get the custom disk size')

    # It is not necessary to initialize these values because they are
    # not used if there is an exception.
    size_in_bytes = 0
    size_in_mib = 0
    size_in_gib = 0

    iso_file_path = os.path.join(model.custom.iso_directory, model.custom.iso_file_name)
    try:
        # Pkexec is not required.
        program = os.path.join(model.application.directory, 'commands', 'file-size')
        command = ['pkexec', program, iso_file_path]
        result, exit_status, signal_status = execute_synchronous(command)
        # size_information = re.search(r'^(\d+)', result)
        # The following regex is a workaround for non-UTF8 encoded
        # scripts such as Cyrillic, because the result from the pkexec
        # processes is preceded with the error:
        # "GLib-CRITICAL g_variant_new_string assertion 'g_utf8_validate
        # (string, -1, NULL)' failed."
        # See https://github.com/PJ-Singh-001/Cubic/issues/420.
        escaped_path = re.escape(iso_file_path)
        size_information = re.search(rf'(\d+)\s*{escaped_path}', result)
        size_in_bytes = int(size_information.group(1))
        size_in_mib = size_in_bytes / MIB
        size_in_gib = size_in_bytes / GIB
        model.iso_file_size = size_in_bytes
    except InterruptException as exception:
        logger.log_value('Unable to get the size of the custom disk', iso_file_path)
        logger.log_value('The exception is', exception)
        message = 'Error. Unable to get the size of the custom disk.'
        displayer.update_label('generate_page__create_iso_image_message', message, True)
        displayer.update_status('generate_page__create_iso_image', ERROR)
        logger.log_value('Propagate exception', exception)
        raise exception
    except Exception as exception:
        logger.log_value('Unable to get the size of the custom disk', iso_file_path)
        logger.log_value('The exception is', exception)
        message = 'Error. Unable to get the size of the custom disk.'
        displayer.update_label('generate_page__create_iso_image_message', message, True)
        displayer.update_status('generate_page__create_iso_image', ERROR)
        logger.log_value('Do not propagate exception', exception)
        return True  # (Error)

    if size_in_bytes > GIB:
        logger.log_value('The size of the custom disk is', f'{locale.format_string("%.2f", size_in_gib, True)} GiB ({size_in_bytes:n} bytes)')
        message = f'Generated {model.custom.iso_file_name}. The disk image size is {locale.format_string("%.2f", size_in_gib, True)} GiB.'
        displayer.update_label('generate_page__create_iso_image_message', message, False)
    else:
        logger.log_value('The size of the custom disk is', f'{locale.format_string("%.2f", size_in_mib, True)} MiB ({size_in_bytes:n} bytes)')
        message = f'Generated {model.custom.iso_file_name}. The disk image size is {locale.format_string("%.2f", size_in_mib, True)} MiB.'
        displayer.update_label('generate_page__create_iso_image_message', message, False)

    displayer.update_status('generate_page__create_iso_image', OK)
    return False  # (No error)


# ----------------------------------------------------------------------
# Get Xorriso Command Functions
# ----------------------------------------------------------------------


def _get_xorriso_command():

    template = constructor.decode(model.status.iso_template)

    # In the xorriso command, the volume_id and boot_image_directory
    # must be single quoted bash strings. Because these values may
    # internally contain single quote characters, escape each single
    # quote character (') by replacing it with the sequence '"'"'.
    # This sequence is defied as:
    #   ' = terminate the original single quoted bash string
    #   " = start a new double quoted bash string
    #   ' = apply the single quite character
    #   " = terminate the new double quoted bash string
    #   ' = restart the original single quoted bash string
    # Note, the triple quotes below delineate the python string.
    volume_id = model.custom.iso_volume_id.replace("'", """'"'"'""")
    boot_image_directory = model.project.directory.replace("'", """'"'"'""")

    complete_template = template.format(volume_id=volume_id, boot_image_directory=boot_image_directory)
    iso_file_path = os.path.join(model.custom.iso_directory, model.custom.iso_file_name)

    # ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~
    # Note: Remember to exclude these files from md5sum.txt in the
    #       update_checksums() function.
    # ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~ ~

    # Exclude the minimal remove file if the minimal install option was
    # not selected.
    if model.layout.minimal_remove_file_name and not model.options.has_minimal_install:
        file_path = os.path.join(                \
            model.layout.squashfs_directory,     \
            model.layout.minimal_remove_file_name)
        exclude_1 = f'-m "{file_path}"'
    else:
        exclude_1 = ''

    # Exclude the install sources backup file if present.
    if model.layout.install_sources_file_name:
        file_path = os.path.join(                                 \
            model.project.custom_disk_directory,                  \
            model.layout.squashfs_directory,                      \
            f'{model.layout.install_sources_file_name}.original')
        exclude_2 = f'-m "{file_path}"'
    else:
        exclude_2 = ''

    command = ('xorriso'                 \
               ' -as mkisofs'            \
               ' -r'                     \
               ' -J'                     \
               ' -joliet-long'           \
               ' -l'                     \
               ' -iso-level 3'           \
               f' {exclude_1}'           \
               f' {exclude_2}'           \
               f' {complete_template}'   \
               f' -o "{iso_file_path}" .')

    return command


# ----------------------------------------------------------------------
# Create Links for Attributes Functions
# ----------------------------------------------------------------------


def create_links_for_attributes():
    """
    If an attribute has more than one valid value, the last file name is
    considered to be the actual file, and prior values should be links
    to this file.
    """

    logger.log_label('Create links for attributes')

    def create_links(attribute, directory_path):
        """
        If an attribute has more than one valid value, the last file
        name is considered to be the actual file, and prior values
        should be links to this file.
        """
        file_names = model.layout.values(attribute, True)
        if len(file_names) > 1:
            file_name = file_names[-1]
            link_names = file_names[:-1]
            for link_name in link_names:
                file_utilities.create_link(directory_path, file_name, link_name)

    # Casper Section
    create_links('casper_directory', model.project.custom_disk_directory)
    directory_path = os.path.join(model.project.custom_disk_directory, model.layout.casper_directory)
    # The initrd file name is never set, so do not create links.
    # create_links('initrd_file_name', directory_path)
    # The vmlinuz file name is never set, so do not create links.
    # create_links('vmlinuz_file_name', directory_path)

    # General Section
    create_links('squashfs_directory', model.project.custom_disk_directory)
    directory_path = os.path.join(model.project.custom_disk_directory, model.layout.squashfs_directory)
    create_links('squashfs_file_name', directory_path)
    create_links('manifest_file_name', directory_path)
    create_links('minimal_remove_file_name', directory_path)
    create_links('standard_remove_file_name', directory_path)
    create_links('size_file_name', directory_path)

    # Minimal Section
    create_links('minimal_squashfs_file_name', directory_path)
    create_links('minimal_manifest_file_name', directory_path)
    create_links('minimal_size_file_name', directory_path)

    # Standard Section
    create_links('standard_squashfs_file_name', directory_path)
    create_links('standard_manifest_file_name', directory_path)
    create_links('standard_size_file_name', directory_path)

    # Live / Installer Section
    create_links('install_sources_file_name', directory_path)
    create_links('live_squashfs_file_name', directory_path)
    create_links('live_manifest_file_name', directory_path)
    create_links('live_size_file_name', directory_path)
    create_links('live_generic_squashfs_file_name', directory_path)
    create_links('live_generic_manifest_file_name', directory_path)
    create_links('live_generic_size_file_name', directory_path)


# ----------------------------------------------------------------------
# Calculate Disk Image Checksum Functions
# ----------------------------------------------------------------------


def calculate_checksum_for_iso():

    logger.log_label('Calculate checksum for ISO')

    model.status.iso_checksum, _ = file_utilities.calculate_md5_hash(model.custom.iso_file_name, model.custom.iso_directory)
    message = f'The checksum is {model.status.iso_checksum}.'
    displayer.update_label('generate_page__calculate_iso_image_checksum_message', message, False)
    time.sleep(SLEEP_0500_MS)

    model.status.iso_checksum_file_name = constructor.construct_custom_iso_checksum_file_name(model.custom.iso_file_name)
    try:
        file_path = os.path.join(model.custom.iso_directory, model.status.iso_checksum_file_name)
        file_utilities.write_line(f'{model.status.iso_checksum}  {model.custom.iso_file_name}', file_path, True)
    except InterruptException as exception:
        message = f'Unable to save the checksum file {model.status.iso_checksum}.{os.linesep}The checksum file is {model.status.iso_checksum_file_name}.'
        displayer.update_label('generate_page__calculate_iso_image_checksum_message', message, True)
        displayer.update_status('generate_page__calculate_iso_image_checksum', ERROR)
        logger.log_value('Propagate exception', exception)
        raise exception
    except Exception as exception:
        message = f'Unable to save the checksum file {model.status.iso_checksum}.{os.linesep}The checksum file is {model.status.iso_checksum_file_name}.'
        displayer.update_label('generate_page__calculate_iso_image_checksum_message', message, True)
        displayer.update_status('generate_page__calculate_iso_image_checksum', ERROR)
        logger.log_value('Do not propagate exception', exception)
        return True  # (Error)

    message = f'The checksum is {model.status.iso_checksum}.{os.linesep}The checksum file is {model.status.iso_checksum_file_name}.'
    displayer.update_label('generate_page__calculate_iso_image_checksum_message', message, False)
    displayer.update_status('generate_page__calculate_iso_image_checksum', OK)
    return False  # (No error)
