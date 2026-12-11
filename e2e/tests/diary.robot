*** Settings ***
Documentation     Diary: food from the catalog, grams, delete, day navigation, water, weight/measurements, workouts.
Resource          ../resources/diary.resource
Suite Setup       Open Mobile Browser
Suite Teardown    Close Browser
Test Setup        Start As Onboarded User
Test Teardown     End Test Session
Force Tags        diary

*** Keywords ***
Weight Log Should Be Empty
    ${weights}=    Api Get    /api/weight
    Should Be Empty    ${weights}

*** Test Cases ***
Food From The Catalog Should Be Added To The Diary
    [Tags]    smoke
    Diary Should Be Open
    Add Catalog Food To Meal    2    гречка    200
    Entry Should Be Listed    Гречка
    Eaten Calories Should Be    220
    ${today}=    Kyiv Today
    ${diary}=    Api Get    /api/diary/${today}
    Should Be Equal As Integers    ${diary}[totals][calories]    220

Entry Grams Should Be Changed And Totals Should Update
    ${today}=    Kyiv Today
    Add Food Over Api    ${today}    Рис варений    100    130    2
    Open Diary
    Open Meal    2
    Click Tid    entry-grams
    Fill Tid    entry-grams-input    50
    Press Keys    ${{ 'css=[data-testid="entry-grams-input"]' }}    Enter
    Eaten Calories Should Be    65
    Tid Text Should Contain    entry-grams    50

Entry Should Be Deleted From The Diary
    ${today}=    Kyiv Today
    Add Food Over Api    ${today}    Банан    120    105    1
    Open Diary
    Open Meal    1
    Entry Should Be Listed    Банан
    Click Tid    entry-delete
    Toast Should Be Shown    ok
    Tid Should Be Gone    entry-row
    Eaten Calories Should Be    0

Day Navigation Should Switch Days And A Swipe Should Move The Week
    ${today}=    Kyiv Today
    ${yesterday}=    Shift Date    ${today}    -1
    Add Food Over Api    ${yesterday}    Вчорашня каша    200    250    1
    Open Diary
    Eaten Calories Should Be    0
    Select Day    ${yesterday}
    Selected Day Should Be    ${yesterday}
    Eaten Calories Should Be    250
    ${url}=    Get Url
    Should Contain    ${url}    d=${yesterday}
    Click Tid    week-today
    Selected Day Should Be    ${today}
    Eaten Calories Should Be    0
    ${next_week}=    Shift Date    ${today}    7
    Swipe Horizontally    ${{ 'css=[data-testid="week-strip"]' }}    300    80
    Wait For Elements State    ${{ 'css=[data-testid="week-day-' + $next_week + '"]' }}    visible    timeout=8s
    Click Tid    week-prev
    Wait For Elements State    ${{ 'css=[data-testid="week-day-' + $today + '"]' }}    visible    timeout=8s

Water Should Be Added And Removed
    Diary Should Be Open
    Open Card    water-card
    Click Tid    water-add-250
    Water Total Should Be    250
    Fill Tid    water-custom    330
    Click Tid    water-custom-add
    Water Total Should Be    580
    Count Of Tid Should Be    water-log    2
    # the undo button sits on the newest log (the last row), so undoing removes the 330 ml log
    Click Tid    water-undo
    Water Total Should Be    250
    Count Of Tid Should Be    water-log    1
    ${today}=    Kyiv Today
    ${water}=    Api Get    /api/water/${today}
    Should Be Equal As Integers    ${water}[water_ml]    250

Weight And Measurements Should Be Saved
    Diary Should Be Open
    Open Card    measurements-card
    Fill Tid    measure-weight    82.5
    Fill Tid    measure-waist_navel    90
    Fill Tid    measure-neck    38
    Click Tid    measure-save
    Toast Should Be Shown    ok
    ${weights}=    Api Get    /api/weight
    Should Be Equal As Numbers    ${weights}[-1][kg]    82.5
    ${plan}=    Api Get    /api/plan
    Should Not Be Equal    ${plan}[body_fat_pct]    ${None}
    Reload
    Diary Should Be Open
    Open Card    measurements-card
    Get Property    ${{ 'css=[data-testid="measure-waist_navel"]' }}    value    ==    90
    Fill Tid    measure-waist_navel    ${EMPTY}
    Click Tid    measure-save
    Toast Should Be Shown    ok
    Reload
    Diary Should Be Open
    Open Card    measurements-card
    Get Property    ${{ 'css=[data-testid="measure-waist_navel"]' }}    value    ==    ${EMPTY}

Invalid Measurement Input Should Be Rejected And Weight Should Be Clearable
    Diary Should Be Open
    Open Card    measurements-card
    Fill Tid    measure-weight    82.5
    Fill Tid    measure-neck    38
    Click Tid    measure-save
    Toast Should Be Shown    ok
    Fill Tid    measure-neck    0
    Click Tid    measure-save
    Toast Should Be Shown    err
    ${rows}=    Api Get    /api/measurements
    Should Be Equal As Numbers    ${rows}[0][neck]    38
    Fill Tid    measure-neck    38
    Fill Tid    measure-weight    ${EMPTY}
    Click Tid    measure-save
    Wait Until Keyword Succeeds    10s    300ms    Weight Log Should Be Empty

A Workout Should Show A MET Preview And Be Saved
    Diary Should Be Open
    Open Card    workouts-card
    Click Tid    workout-type-running
    Tid Should Be Visible    workout-estimate
    # 9.8 MET x 85 kg x 3.5 / 200 x 30 min = 437.3 (the form defaults to 30 minutes)
    ${estimate}=    Text Of Tid    workout-estimate
    Should Contain    ${estimate}    437
    Click Tid    workout-duration-plus
    Click Tid    workout-duration-plus
    ${estimate}=    Text Of Tid    workout-estimate
    Should Contain    ${estimate}    583    # 40 minutes: 14.5775 kcal per minute
    Click Tid    workout-save
    Toast Should Be Shown    ok
    Count Of Tid Should Be    workout-row    1
    ${today}=    Kyiv Today
    ${acts}=    Api Get    /api/activities    ${{ {'date': $today} }}
    Should Be Equal    ${acts}[0][activity_type]    running
    Should Be Equal As Integers    ${acts}[0][duration_minutes]    40
    Click Tid    workout-delete
    Tid Should Be Gone    workout-row
