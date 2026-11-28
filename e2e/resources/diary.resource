*** Settings ***
Documentation     Page object: the diary (week strip, meals, water, measurements, workouts).
Resource          common.resource

*** Keywords ***
Open Diary
    [Arguments]    ${query}=
    Open App    /${query}
    Tid Should Be Visible    week-strip    15s

Open Meal
    [Arguments]    ${meal}
    ${expanded}=    Get Attribute    ${{ 'css=[data-testid="meal-' + str($meal) + '-toggle"]' }}    aria-expanded
    IF    '${expanded}' != 'true'
        Click Tid    meal-${meal}-toggle
    END
    Tid Should Be Visible    meal-search

Search Product In Meal
    [Arguments]    ${query}
    Fill Tid    meal-search    ${query}
    Wait For Elements State    css=[data-testid="search-result"] >> nth=0    visible    timeout=10s

Add Searched Product
    [Arguments]    ${grams}
    Click    css=[data-testid="search-result"] >> nth=0
    Tid Should Be Visible    product-sheet
    Fill Tid    sheet-grams    ${grams}
    Click Tid    sheet-add
    Tid Should Be Gone    product-sheet

Add Catalog Food To Meal
    [Arguments]    ${meal}    ${query}    ${grams}
    Open Meal    ${meal}
    Search Product In Meal    ${query}
    Add Searched Product    ${grams}

Entry Should Be Listed
    [Arguments]    ${name}
    Wait For Elements State    css=[data-testid="entry-product"]:has-text("${name}")    visible    timeout=10s

Eaten Calories Should Be
    [Arguments]    ${kcal}
    Wait Until Keyword Succeeds    10s    300ms    Eaten Calories Equal    ${kcal}

Eaten Calories Equal
    [Arguments]    ${kcal}
    ${text}=    Text Of Tid    eaten-kcal
    ${digits}=    Evaluate    ''.join(ch for ch in $text if ch.isdigit())
    Should Be Equal As Strings    ${digits}    ${kcal}

Select Day
    [Arguments]    ${iso}
    Click Tid    week-day-${iso}

Selected Day Should Be
    [Arguments]    ${iso}
    Get Attribute    ${{ 'css=[data-testid="week-day-' + $iso + '"]' }}    aria-selected    ==    true

Open Card
    [Arguments]    ${card_id}
    ${expanded}=    Get Attribute    ${{ 'css=[data-testid="' + $card_id + '-toggle"]' }}    aria-expanded
    IF    '${expanded}' != 'true'
        Click Tid    ${card_id}-toggle
    END

Water Total Should Be
    [Arguments]    ${ml}
    Wait Until Keyword Succeeds    8s    300ms    Water Total Equals    ${ml}

Water Total Equals
    [Arguments]    ${ml}
    ${text}=    Text Of Tid    water-total
    Should Be Equal As Strings    ${text.split()[0]}    ${ml}
