*** Settings ***
Documentation     Page object: barcode scanner. The camera is a fake device, so barcodes are read from a PNG that is
...               "picked from the gallery" (the scanner decodes it with the same zxing reader it uses for the video).
Resource          common.resource

*** Keywords ***
Open Scanner
    Click Tid    composer-camera
    Tid Should Be Visible    scanner

Scan Barcode Image
    [Arguments]    ${code}
    ${path}=    Create Barcode Image    ${code}    ${OUTPUT DIR}${/}barcodes${/}${code}.png
    Upload File By Selector    ${{ 'css=[data-testid="scanner-gallery-input"]' }}    ${path}

Product Sheet Should Show
    [Arguments]    ${title}
    Tid Should Be Visible    product-sheet    20s
    Wait For Elements State    css=[data-testid="product-sheet"] >> text=${title}    visible    timeout=10s

Take Scanner Photo
    [Documentation]    Opens the scanner and presses the shutter; the picture is attached to the composer, not sent.
    Open Scanner
    Wait For Elements State    css=[data-testid="scanner"] video    attached    timeout=10s
    Sleep    1500ms
    Click Tid    scanner-shutter
    Tid Should Be Gone    scanner
    Tid Should Be Visible    composer-attachment    15s

Chat Call Count
    [Documentation]    How many chat requests the fake AI server has received so far.
    ${calls}=    Mock Requests
    ${chat}=    Evaluate    [c for c in $calls if c.get('kind') == 'chat']
    ${n}=    Get Length    ${chat}
    RETURN    ${n}

Pick Gallery Photos
    [Documentation]    Opens the scanner and picks several pictures at once from the gallery; they all land in the composer.
    [Arguments]    ${count}
    Open Scanner
    ${paths}=    Create List
    FOR    ${i}    IN RANGE    ${count}
        ${code}=    Ean13    70${i}
        ${path}=    Create Barcode Image    ${code}    ${OUTPUT DIR}${/}barcodes${/}pick${i}.png
        Append To List    ${paths}    ${path}
    END
    Upload File By Selector    ${{ 'css=[data-testid="scanner-gallery-input"]' }}    @{paths}
    Tid Should Be Gone    scanner

Drag Images Over Page
    [Documentation]    Fires the window-level dragenter a file drag from the desktop would (the highlight shows while it lasts).
    [Arguments]    ${count}=2
    Evaluate JavaScript    ${None}    async () => {
    ...    window.__dt = new DataTransfer();
    ...    for (let i = 0; i < ${count}; i++) {
    ...      const c = document.createElement('canvas'); c.width = 120; c.height = 90;
    ...      const g = c.getContext('2d'); g.fillStyle = 'hsl(' + (i * 70) + ', 55%, 45%)'; g.fillRect(0, 0, 120, 90);
    ...      const b = await new Promise((r) => c.toBlob(r, 'image/png'));
    ...      window.__dt.items.add(new File([b], 'drop' + i + '.png', {type: 'image/png'}));
    ...    }
    ...    window.dispatchEvent(new DragEvent('dragenter', {dataTransfer: window.__dt, bubbles: true, cancelable: true}));
    ...  }

Drop Dragged Images
    Evaluate JavaScript    ${None}    () => window.dispatchEvent(new DragEvent('drop', {dataTransfer: window.__dt, bubbles: true, cancelable: true}))
