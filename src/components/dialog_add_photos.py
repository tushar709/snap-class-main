import hashlib
import streamlit as st
from src.utils.image_utils import load_rgb_pil_image


@st.dialog('Capture or upload photos')
def add_photos_dialog():
    st.write('Add classroom photos to scan for attendance.')

    if 'photo_tab' not in st.session_state:
        st.session_state.photo_tab = 'Camera'
    if 'added_photo_hashes' not in st.session_state:
        st.session_state.added_photo_hashes = set()

    t1, t2 = st.columns(2)

    with t1:
        type_camera = "primary" if st.session_state.photo_tab == 'Camera' else 'tertiary'
        if st.button('Camera', type=type_camera, width='stretch', key='tab_btn_camera'):
            st.session_state.photo_tab = 'Camera'
            st.rerun()

    with t2:
        type_upload = "primary" if st.session_state.photo_tab == 'upload' else 'tertiary'
        if st.button('Upload', type=type_upload, width='stretch', key='tab_btn_upload'):
            st.session_state.photo_tab = 'upload'
            st.rerun()

    if st.session_state.photo_tab == 'Camera':
        cam_photo = st.camera_input('Take Snapshot', key='dialog_cam')
        if cam_photo is not None:
            raw = cam_photo.getvalue()
            img_hash = hashlib.md5(raw).hexdigest()
            if img_hash not in st.session_state.added_photo_hashes:
                st.session_state.attendance_images.append(load_rgb_pil_image(raw))
                st.session_state.added_photo_hashes.add(img_hash)
                st.toast('Photo captured!')

    if st.session_state.photo_tab == 'upload':
        upload_files = st.file_uploader(
            'Choose image files',
            type=['jpg', 'png', 'jpeg'],
            accept_multiple_files=True,
            key='dialoge_upload',
        )
        if upload_files:
            added_count = 0
            for f in upload_files:
                raw = f.getvalue()
                img_hash = hashlib.md5(raw).hexdigest()
                if img_hash not in st.session_state.added_photo_hashes:
                    st.session_state.attendance_images.append(load_rgb_pil_image(raw))
                    st.session_state.added_photo_hashes.add(img_hash)
                    added_count += 1
            if added_count > 0:
                st.toast(f'{added_count} photo(s) uploaded!')

    st.caption(f"Total photos queued: **{len(st.session_state.attendance_images)}**")
    st.divider()
    if st.button('Done', type='primary', width='stretch', key='done_photos_btn'):
        st.rerun()
