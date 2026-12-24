package org.triplebit.sdk;

/** Non-publishing update preview, either staged success or rejected by SHACL. */
public sealed interface UpdatePreviewResult permits UpdatePreview, UpdatePreviewRejection {
    String version();
    Boolean shaclConforms();
}
