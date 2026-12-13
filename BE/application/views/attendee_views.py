from application.impersonation_scope import scoped_queryset
from application.impersonation import acting_user
"""
@ copyright: Bakney SRL
"""

from django.http import HttpResponse
from django.utils.dateparse import parse_datetime
from icalendar import Calendar, Event
from rest_framework.exceptions import ValidationError, NotFound
from rest_framework.response import Response
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes

from application.utils.attendance_utils import get_extended_prop_for_attendance_day, map_unlinked_attendance, \
    get_course_colors
from core.middleware import IsAuthenticated
from application.permissions_registry import check_collaborator_permission
from application.utils.global_calendar import can_manage_events, event_datetime, mutate_events
from rest_framework.permissions import AllowAny

from application.models import AttendanceRegistry, AttendanceDay, GlobalCalendarEvents, Reminders
from application.models.carnet_models import CarnetSubscription
from application.models.courses_models import Course, CourseSubscription
from application.models.subscriptions_models import Subscription
from application.models.user_models import SportAssociation, User, Instructor
from datetime import datetime, timedelta

import logging

from application.permissions import IsAssociationUser, IsAthleteUser
from application.utils.api_utils import is_valid_uuid, ColorPalette, get_seconds_from_reminder_units, \
    REMINDER_UNITS_MAP_TEXT
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

logger = logging.getLogger(__name__)


@api_view(['POST', 'DELETE'])
@permission_classes([IsAuthenticated, IsAssociationUser])
def calendar_update(request, uid):
    """
    API endpoint to update the calendar of a course
    """


    check_collaborator_permission(request)
    is_valid_uuid(uid)

    logger.info("calendar_update -> init -> user: {}".format(request.user.user_id))

    if request.method == 'DELETE':
        logger.info("calendar_update -> delete -> user: {}".format(request.user.user_id))
        sport_association = scoped_queryset(request, SportAssociation.objects).get(user=request.user)
        course = scoped_queryset(request, Course.objects).filter(sport_association=sport_association, course_id=uid).first()
        with transaction.atomic():
            course_attendance_registry = scoped_queryset(request, AttendanceRegistry.objects).select_for_update().filter(
                course=course,
            ).first()

            if course_attendance_registry is None or \
                    course_attendance_registry.status != AttendanceRegistry.PUBLISHED:
                return Response({'msg': 'cannot delete a draft.'}, status.HTTP_400_BAD_REQUEST)

            registry_events = list(course_attendance_registry.events or [])
            requested_event_id = request.data.get('event_id')

            if requested_event_id is None:
                event_ids = [event['event_id'] for event in registry_events if event.get('event_id')]
                Reminders.objects.filter(
                    event_id__in=event_ids,
                    sport_association=sport_association,
                ).delete()
                course_attendance_registry.delete()
                AttendanceRegistry.objects.create(
                    course=course,
                    events=[],
                    status=AttendanceRegistry.DRAFT,
                )
                return Response({"message": "Calendar updated."}, status=status.HTTP_200_OK)

            current_event = next(
                (
                    event for event in registry_events
                    if str(event.get('event_id')) == str(requested_event_id)
                ),
                None,
            )
            if current_event is None:
                return Response({"message": "Event deleted."}, status=status.HTTP_200_OK)

            selected_events = [current_event]
            group_id = request.data.get('groupId')
            if group_id is not None:
                group_events = [
                    event for event in registry_events
                    if event.get('extendedProps', {}).get('groupId') == group_id
                ]
                before = request.data.get('before')
                current_start = parse_datetime(str(current_event['start']))
                if before is True:
                    selected_events = [
                        event for event in group_events
                        if parse_datetime(str(event['start'])) <= current_start
                    ]
                elif before is False:
                    selected_events = [
                        event for event in group_events
                        if parse_datetime(str(event['start'])) >= current_start
                    ]
                else:
                    selected_events = group_events

                if current_event not in selected_events:
                    selected_events.append(current_event)

            deleted_event_ids = [
                event['event_id'] for event in selected_events if event.get('event_id')
            ]
            deleted_event_id_strings = {str(event_id) for event_id in deleted_event_ids}

            attendance_days = scoped_queryset(request, AttendanceDay.objects).filter(
                attendance_registry=course_attendance_registry,
            )
            attendance_days.filter(associated_event__in=deleted_event_ids).delete()

            # Historical attendance rows may predate associated_event. Keep an exact
            # title/date fallback for those rows only; current rows are deleted by ID.
            legacy_attendance = Q()
            for event in selected_events:
                event_start = parse_datetime(str(event.get('start', '')))
                if event_start is not None:
                    legacy_attendance |= Q(
                        associated_event__isnull=True,
                        title=event.get('title'),
                        date=event_start,
                    )
            if legacy_attendance:
                attendance_days.filter(legacy_attendance).delete()

            Reminders.objects.filter(
                event_id__in=deleted_event_ids,
                sport_association=sport_association,
            ).delete()
            course_attendance_registry.events = [
                event for event in registry_events
                if str(event.get('event_id')) not in deleted_event_id_strings
            ]
            course_attendance_registry.save(update_fields=['events'])

            return Response({"message": "Event deleted."}, status=status.HTTP_200_OK)

    # getting body
    data = request.data

    if ('events' not in data.keys() or 'status' not in data.keys()) \
            and len(data.keys()) != 2:
        raise ValidationError("Missing or wrong events data.")

    if data['status'] not in [AttendanceRegistry.DRAFT, AttendanceRegistry.PUBLISHED]:
        raise ValidationError("Status not valid.")

    sport_association = scoped_queryset(request, SportAssociation.objects).get(user=request.user)
    course = scoped_queryset(request, Course.objects).filter(sport_association=sport_association, course_id=uid).first()

    if course is None:
        raise NotFound("Course not found.")

    course_attendance_registry = scoped_queryset(request, AttendanceRegistry.objects).filter(course=course).first()

    events_ids = [event['event_id'] for event in data['events']]
    reminders = Reminders.objects.filter(sport_association=sport_association, event_id__in=events_ids)
    # loop through events to update reminders
    for event in data['events']:
        current_reminder = reminders.filter(event_id=event['event_id']).first()
        if current_reminder is None and 'extendedProps' in event.keys() and \
                'reminder_enabled' in event['extendedProps'] and \
                event['extendedProps']['reminder_enabled']:
            start_date = parse_datetime(event['start'])
            subtract_seconds = get_seconds_from_reminder_units(
                event['extendedProps']['reminder_amount'],
                event['extendedProps']['reminder_unit']
            )
            send_at = start_date - timedelta(seconds=subtract_seconds)
            reminder_text = f"{event['extendedProps']['reminder_amount']} {REMINDER_UNITS_MAP_TEXT[event['extendedProps']['reminder_unit']]}"
            instructor = None
            if 'extendedProps' in event.keys() and 'instructor' in event['extendedProps']:
                try:
                    instructor_id = event['extendedProps']['instructor']['instructor_id']
                    instructor = Instructor.objects.filter(user=request.user, instructor_id=instructor_id).first()
                except Exception as e:
                    logger.error(f"Error getting instructor: {e}")
            reminder = Reminders.objects.create(
                event_id=event['event_id'],
                event_title=event['title'],
                event_description=event['extendedProps'][
                    'description'] if 'extendedProps' in event.keys() and 'description' in event[
                    'extendedProps'] else '',
                event_course_title=event['extendedProps'][
                    'course_title'] if 'extendedProps' in event.keys() and 'course_title' in event[
                    'extendedProps'] else None,
                event_reminder_text=reminder_text,
                send_at=send_at,
                user=request.user,
                instructor=instructor,
                sport_association=sport_association
            )
            reminder.save()
        elif current_reminder is not None and 'extendedProps' in event.keys() and \
                'reminder_enabled' in event['extendedProps'] and \
                not event['extendedProps']['reminder_enabled']:
            current_reminder.delete()
        # update reminder
        elif current_reminder is not None and 'extendedProps' in event.keys() and \
                'reminder_enabled' in event['extendedProps']:
            start_date = parse_datetime(event['start'])
            subtract_seconds = get_seconds_from_reminder_units(
                event['extendedProps']['reminder_amount'],
                event['extendedProps']['reminder_unit']
            )
            send_at = start_date - timedelta(seconds=subtract_seconds)
            instructor = None
            if 'extendedProps' in event.keys() and 'instructor' in event['extendedProps']:
                try:
                    instructor_id = event['extendedProps']['instructor']['instructor_id']
                    instructor = Instructor.objects.filter(user=request.user, instructor_id=instructor_id).first()
                except Exception as e:
                    logger.error(f"Error getting instructor: {e}")

            reminder_text = f"{event['extendedProps']['reminder_amount']} {REMINDER_UNITS_MAP_TEXT[event['extendedProps']['reminder_unit']]}"
            current_reminder.event_title = event['title']
            current_reminder.event_description = event['extendedProps'][
                'description'] if 'extendedProps' in event.keys() and 'description' in event['extendedProps'] else ''
            current_reminder.event_course_title = event['extendedProps'][
                'course_title'] if 'extendedProps' in event.keys() and 'course_title' in event[
                'extendedProps'] else None
            current_reminder.event_reminder_text = reminder_text
            current_reminder.send_at = send_at
            current_reminder.instructor = instructor
            current_reminder.save()

    if course_attendance_registry is None:
        course_attendance_registry = AttendanceRegistry.objects.create(
            course=course,
            status=data['status'],
            events=data['events']
        )
        course_attendance_registry.save()

        # generating the attendance rows
        if data['status'] == AttendanceRegistry.PUBLISHED:
            for event in data['events']:
                AttendanceDay.objects.create(
                    attendance_registry=course_attendance_registry,
                    title=event['title'],
                    date=event['start'],
                    associated_event=event['event_id'] if 'event_id' in event.keys() else None
                ).save()

        logger.info("calendar_update -> ended -> NEW REGISTRY -> user: {}".format(request.user.user_id))
        return Response({"message": "Calendar updated."}, status=status.HTTP_200_OK)

    # generating the attendance rows
    if course_attendance_registry.status == AttendanceRegistry.DRAFT:

        course_attendance_registry.events = data['events']
        course_attendance_registry.status = data['status']
        course_attendance_registry.save()

        if data['status'] == AttendanceRegistry.PUBLISHED:
            for event in data['events']:
                AttendanceDay.objects.create(
                    attendance_registry=course_attendance_registry,
                    title=event['title'],
                    date=event['start'],
                    associated_event=event['event_id'] if 'event_id' in event.keys() else None
                ).save()
        logger.info("calendar_update -> ended -> UPDATE REGISTRY -> user: {}".format(request.user.user_id))
        return Response({"message": "Calendar updated."}, status=status.HTTP_200_OK)

    if course_attendance_registry.status == AttendanceRegistry.PUBLISHED:

        # add only new events
        for event in data['events']:

            event_from_registry = None
            for idx, current_event in enumerate(course_attendance_registry.events):
                if current_event['event_id'] == event['event_id']:
                    event_from_registry = idx
                    break

            if event_from_registry is None:
                course_attendance_registry.events.append(event)
                AttendanceDay.objects.create(
                    attendance_registry=course_attendance_registry,
                    title=event['title'],
                    date=event['start'],
                    associated_event=event['event_id'] if 'event_id' in event.keys() else None
                ).save()
            else:
                # update event in db
                attendance_day = scoped_queryset(request, AttendanceDay.objects).filter(
                    attendance_registry=course_attendance_registry,
                    date=course_attendance_registry.events[event_from_registry]['start']).first()

                # update event
                course_attendance_registry.events[event_from_registry]['title'] = event['title']
                course_attendance_registry.events[event_from_registry]['start'] = str(event['start'])
                course_attendance_registry.events[event_from_registry]['end'] = str(event['end'])
                course_attendance_registry.events[event_from_registry]['allDay'] = event['allDay']
                # className if present
                if 'className' in event.keys():
                    course_attendance_registry.events[event_from_registry]['className'] = event['className']
                course_attendance_registry.events[event_from_registry]['extendedProps'] = event['extendedProps']

                if attendance_day is not None:
                    attendance_day.title = event['title']
                    attendance_day.date = event['start']
                    attendance_day.save()

        course_attendance_registry.events = sorted(course_attendance_registry.events, key=lambda k: k['start'])
        course_attendance_registry.save()
        logger.info("calendar_update -> ended -> UPDATE REGISTRY -> user: {}".format(request.user.user_id))
        return Response({"message": "Calendar updated."}, status=status.HTTP_200_OK)
    return Response({"message": "Calendar is already published."}, status=status.HTTP_412_PRECONDITION_FAILED)


@api_view(['GET'])
@permission_classes([AllowAny])
def calendar(request, uid):
    """
    API endpoint to get the calendar for the current course
    """


    is_valid_uuid(uid)

    course = scoped_queryset(request, Course.objects).filter(course_id=uid).first()

    if course is None:
        raise NotFound("Course not found.")

    course_attendance_registry = scoped_queryset(request, AttendanceRegistry.objects).filter(course=course).first()
    google_sync_enabled = False
    if request.user.is_authenticated:
        if request.user.is_collaborator is False:
            google_sync_enabled = request.user.google_sync_enabled
        else:
            try:
                request, has_permission = IsAuthenticated.has_permission_and_return_request(request=request)
                if acting_user(request):
                        google_sync_enabled = acting_user(request).google_sync_enabled
            except Exception as e:
                logger.info(e)
    data = {
        'status': AttendanceRegistry.DRAFT,
        'events': [],
        'course': {
            'title': course.title,
        },
        'sport_association': {
            'denomination': course.sport_association.denomination,
            'logo': course.sport_association.logo,
        },
        'google_calendar_id': course.google_calendar_id,
        'google_sync_enabled': google_sync_enabled,
    }

    if course_attendance_registry is not None:
        data['events'] = course_attendance_registry.events
        for event in data['events']:
            if 'extendedProps' in event.keys() and 'description' not in event['extendedProps'].keys():
                event['extendedProps']['description'] = f"{course_attendance_registry.course.title} - {event['title']}"
        data['status'] = course_attendance_registry.status
        return Response({'data': data}, status=status.HTTP_200_OK)

    return Response({'data': data}, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAuthenticated, IsAssociationUser])
def attendees_update(request, uid, attendance_day_uid):
    """
    API endpoint to update an attendance registry event
    """


    is_valid_uuid(uid)
    is_valid_uuid(attendance_day_uid)

    logger.info("attendees_update -> init -> user: {}".format(request.user.user_id))
    # getting body
    data = request.data

    if 'attendees' not in data.keys() or len(data.keys()) != 1:
        raise ValidationError("Missing or wrong events data.")

    sport_association = scoped_queryset(request, SportAssociation.objects).get(user=request.user)
    course = scoped_queryset(request, Course.objects).filter(sport_association=sport_association, course_id=uid).first()

    if course is None:
        raise NotFound("Course not found.")

    course_attendance_registry = scoped_queryset(request, AttendanceRegistry.objects).filter(course=course).first()

    if course_attendance_registry is None:
        raise NotFound("Course Attendance Registry not found.")

    event_day = scoped_queryset(request, AttendanceDay.objects).filter(attendance_registry=course_attendance_registry,
                                             attendance_day_id=attendance_day_uid).first()
    if event_day is None:
        raise NotFound("Course Event day not found.")

    # check if attendees is None
    if event_day.attendees is None:
        event_day.attendees = []

    # iterate over the old attendees and reset the carnet if there is one
    for attendee in event_day.attendees:
        if attendee not in data['attendees']:
            # getting course subscription
            course_subscription = scoped_queryset(request, CourseSubscription.objects.all_objects()).filter(
                course_subscription_id=attendee['course_subscription_id']).first()
            # getting the carnets of the course subscription
            carnets = scoped_queryset(request, CarnetSubscription.objects).filter(
                Q(course_subscription=course_subscription) |
                Q(course_subscription__isnull=True),
                subscription=course_subscription.subscription,
                subscription__sport_association=sport_association,
                disabled=False,
            ).order_by('-creation_date')
            carnet_found = False
            for c in carnets:
                # check if lessons is in the current carnet
                for lesson in c.meta['lessons_registry']:
                    if not 'attendance_day_id' in lesson.keys():
                        lesson['attendance_day_id'] = None
                    # found a lesson in the current carnet
                    if lesson['course']['id'] == str(course.course_id) \
                            and (
                            datetime.fromisoformat(lesson['date']).strftime('%Y/%m/%d') \
                            == event_day.date.strftime('%Y/%m/%d') \
                            or lesson['attendance_day_id'] == event_day.attendance_day_id):
                        c.meta['lessons_registry'].remove(lesson)
                        c.meta['lessons_left'] += 1
                        c.save()
                        carnet_found = True
                        break
                if carnet_found:
                    break

    final_attendees = data['attendees']

    # iterate over attendees and update the carnet if there is one
    for attendee in data['attendees']:
        # if already in the list, skip
        if attendee in event_day.attendees:
            continue

        # get course subscription
        course_subscription = scoped_queryset(request, CourseSubscription.objects).filter(
            course_subscription_id=attendee['course_subscription_id']).first()
        # check if there is a carnet
        if course_subscription:
            # enable when using postgresql in every environment
            # carnet = CarnetSubscription.objects.filter(
            #     course_subscription=course_subscription,
            #     meta__contains={"lessons_left": {"$gt": 0}}
            # ).first()
            carnets = scoped_queryset(request, CarnetSubscription.objects).filter(
                Q(course_subscription=course_subscription) |
                Q(course_subscription__isnull=True),
                subscription=course_subscription.subscription,
                subscription__sport_association=sport_association,
                disabled=False,
            ).order_by('-creation_date')
            carnet = None
            # check if there is a carnet with lessons left
            for c in carnets:
                if c.meta['lessons_left'] > 0:
                    if carnet is None or (
                            carnet is not None and
                            carnet.meta['lessons_left'] > c.meta['lessons_left']
                    ):
                        carnet = c
            # end enable when using postgresql in every environment

            if carnet:
                if carnet.meta['lessons_left'] == 0:
                    return Response({"msg": "Carnet finito."},
                                    status=status.HTTP_412_PRECONDITION_FAILED)
                if carnet.payment is not None and carnet.payment.paid is False:
                    return Response({"msg": "Il carnet non è ancora stato pagato."},
                                    status=status.HTTP_412_PRECONDITION_FAILED)
                # update meta
                carnet.meta['lessons_left'] -= 1
                carnet.meta['lessons_registry'].append({
                    "date": str(event_day.date),
                    "attendance_day_id": str(event_day.attendance_day_id),
                    "course": {
                        "id": str(course.course_id),
                        "title": course.title,
                    },
                    "title": event_day.title,
                })
                carnet.save()
            elif carnets.count() > 0:
                return Response({
                    "message": "Carnet is already finished.",
                    "associate_name": course_subscription.subscription.associate.get_full_name()
                }, status=status.HTTP_412_PRECONDITION_FAILED)

    event_day.attendees = final_attendees
    event_day.save()
    logger.info("attendees_update -> ended -> UPDATE REGISTRY -> user: {}".format(request.user.user_id))
    return Response({"message": "Attendance Registry updated."}, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated, IsAssociationUser])
def attendees(request, uid):
    """
    API endpoint to get the attendance registry for the current course
    """


    is_valid_uuid(uid)

    logger.info("attendees -> init -> user: {}".format(request.user.user_id))
    sport_association = scoped_queryset(request, SportAssociation.objects).get(user=request.user)
    course = scoped_queryset(request, Course.objects).filter(sport_association=sport_association, course_id=uid).first()
    data = {
        'events': [],
    }

    if course is None:
        raise NotFound("Course not found.")

    course_attendance_registry = scoped_queryset(request, AttendanceRegistry.objects).filter(course=course).first()

    if course_attendance_registry is None:
        return Response({'data': data}, status=status.HTTP_200_OK)

    map_unlinked_attendance(course_attendance_registry)

    events = scoped_queryset(request, AttendanceDay.objects).filter(attendance_registry=course_attendance_registry).select_related('attendance_registry', 'attendance_registry__course').order_by('date')


    for event in events:
        event_attendees = []
        if event.attendees is not None:
            event_attendees = event.attendees
        # get expected absences and resolve associate full name
        if event.expected_absences is not None:
            for attendee in event.expected_absences:
                courseSubscription = scoped_queryset(request, CourseSubscription.objects).filter(
                    course_subscription_id=attendee['course_subscription_id']).first()
                if courseSubscription is not None:
                    attendee['associate_name'] = courseSubscription.subscription.associate.get_full_name()
        else:
            event.expected_absences = []

        events_data = event.attendance_registry.events
        extended_props = {}
        allDay = False
        start = None
        end = None
        # parse events data which is a jsonfield
        if events_data is not None:
            for e in events_data:
                # check same date
                if datetime.strptime(e['start'], '%Y-%m-%dT%H:%M:%S.%fZ').strftime('%Y/%m/%d %H:%M')[:-3] \
                        == event.date.strftime('%Y/%m/%d %H:%M')[:-3]:
                    if event.associated_event is not None and str(event.associated_event) != e['event_id']:
                        # if the event is not the same, skip
                        continue
                    if 'extendedProps' in e.keys():
                        extended_props = get_extended_prop_for_attendance_day(event)
                    if 'allDay' in e.keys():
                        allDay = e['allDay']
                    else:
                        allDay = False
                    if 'start' in e.keys():
                        start = e['start']
                    if 'end' in e.keys():
                        end = e['end']
                    break

        data['events'].append({
            "title": event.title,
            "allDay": allDay,
            "extended_props": extended_props,
            "attendance_day_id": event.attendance_day_id,
            "attendance_registry": event.attendance_registry.attendance_registry_id,
            "date": event.date,
            "start": start,
            "end": end,
            "attendees": event_attendees,
            "expected_absences": [a['associate_name'] if 'associate_name' in a else '<rimosso>' for a in event.expected_absences],
        })

    logger.info("attendees -> ended -> user: {}".format(request.user.user_id))
    return Response({'data': data}, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated, IsAssociationUser | IsAthleteUser])
def subscription_attendance(request, uid):
    """
    API endpoint to get the attendance registry for the current course
    """

    is_valid_uuid(uid)

    # get course query string
    selected_course_id = request.query_params.get('course', 'all')

    logger.info("subscription_attendance -> init -> user: {}".format(request.user.user_id))
    if request.user.role == User.ATHLETE:
        subscription = scoped_queryset(request, Subscription.objects).filter(user=request.user, subscription_id=uid).first()
    else:
        sport_association = scoped_queryset(request, SportAssociation.objects).get(user=request.user)
        subscription = scoped_queryset(request, Subscription.objects).filter(sport_association=sport_association, subscription_id=uid).first()
    # get course subscriptions for the current subscription
    if selected_course_id == 'all':
        course_subscriptions = scoped_queryset(request, CourseSubscription.objects.all_objects()).filter(subscription=subscription).select_related('subscription__associate')
    else:
        course_subscriptions = scoped_queryset(request, CourseSubscription.objects.all_objects()).filter(subscription=subscription, course__course_id=selected_course_id).select_related('subscription__associate')
    if subscription is None:
        # a subscription the caller cannot see has no attendance
        course_subscriptions = course_subscriptions.none()
    # get courses from course subscriptions
    courses = []
    courses_detailed = []
    for c in course_subscriptions:
        if c.course is not None and c.course.course_id not in courses:
            courses.append(c.course.course_id)
            courses_detailed.append({
                "course_id": c.course.course_id,
                "title": c.course.title,
            })

    # get attendance registry for each course subscription
    attendance_registries = scoped_queryset(request, AttendanceRegistry.objects).filter(course_id__in=courses)
    # get attendance days for each attendance registry
    attendance_days_full = scoped_queryset(request, AttendanceDay.objects).filter(attendance_registry__in=attendance_registries).order_by('-date')
    attendance_days = []

    course_subscriptions_list = [str(x) for x in course_subscriptions.values_list('course_subscription_id', flat=True)]

    # filter attendance days by searching for course_subscription_id in attendees
    for att in attendance_days_full:
        if att.attendees:
            for c in att.attendees:
                if c['course_subscription_id'] in course_subscriptions_list:
                    attendance_days.append(att)

    data = {
        'attendance_days': [],
        'courses': courses_detailed,
        'stats': {
            "total_attendance_last_30_days": 0,
            "total_absences_last_30_days": 0,
            "total_attendance": len(attendance_days),
            "total_absences": 0,
        }
    }

    for attendance_day in attendance_days:
        data['attendance_days'].append({
            "title": attendance_day.title,
            "attendance_day_id": attendance_day.attendance_day_id,
            "attendance_registry": attendance_day.attendance_registry.attendance_registry_id,
            "course": {
                "course_id": attendance_day.attendance_registry.course.course_id,
                "title": attendance_day.attendance_registry.course.title,
            },
            "date": attendance_day.date,
        })
        # if attendance_day.date in the last 30 days increment the total_attendance_last_30_days
        if attendance_day.date >= timezone.now() - timedelta(days=30):
            data['stats']['total_attendance_last_30_days'] += 1

    logger.info("subscription_attendance -> ended -> user: {}".format(request.user.user_id))
    return Response({'data': data}, status=status.HTTP_200_OK)


def _lesson_details(event, course_title, locations):
    """What an athlete reads about one lesson: the course, the lesson notes, the instructors' names and the course venues."""
    extended = event.get('extendedProps')
    extended = extended if isinstance(extended, dict) else {}
    description = extended.get('description')
    instructor = extended.get('instructor')
    if isinstance(instructor, dict):
        instructor = [instructor]
    instructors = []
    for item in instructor if isinstance(instructor, list) else []:
        label = item.get('label') if isinstance(item, dict) else None
        if isinstance(label, str) and label.strip():
            instructors.append(label.strip())
    return {
        'course': course_title,
        'description': description if isinstance(description, str) and description.strip() else None,
        'instructors': instructors,
        'locations': locations,
    }


@api_view(['GET'])
@permission_classes([IsAuthenticated, IsAssociationUser | IsAthleteUser])
def subscription_calendar(request, uid):
    """
    API endpoint to get the attendance registry for the current course
    """


    is_valid_uuid(uid)

    logger.info("subscription_calendar -> init -> user: {}".format(request.user.user_id))
    if request.user.role == User.ATHLETE:
        subscription = scoped_queryset(request, Subscription.objects).filter(user=request.user, subscription_id=uid).first()
    else:
        sport_association = scoped_queryset(request, SportAssociation.objects).get(user=request.user)
        subscription = scoped_queryset(request, Subscription.objects).filter(sport_association=sport_association, subscription_id=uid).first()
    # get course subscriptions for the current subscription
    courses = scoped_queryset(request, CourseSubscription.objects).filter(subscription=subscription).values_list('course__course_id', flat=True)
    if subscription is None:
        # a subscription the caller cannot see has no events
        courses = courses.none()
    registries = scoped_queryset(request, AttendanceRegistry.objects).filter(course_id__in=courses)

    events = []
    for registry in registries:
        if registry.events:
            locations = None
            for event in registry.events:
                title, start, end, all_day = event['title'], event['start'], event['end'], event['allDay']
                if locations is None:
                    locations = [{'title': location.title, 'address': location.address}
                                 for location in registry.course.locations.order_by('title', 'course_location_id')]
                events.append({
                    "title": f"{title} ({registry.course.title})",
                    "start": start,
                    "end": end,
                    "allDay": all_day,
                    "extendedProps": _lesson_details(event, registry.course.title, locations),
                })

    data = {
        'events': events,
    }

    logger.info("subscription_calendar -> ended -> user: {}".format(request.user.user_id))
    return Response({'data': data}, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated, IsAssociationUser])
def full_events_calendar(request):
    """
    API endpoint to get the attendance registry for the current course
    """
    check_collaborator_permission(request)
    if request.user.role == User.ATHLETE:
        return Response({'error': 'not allowed.'}, status=status.HTTP_403_FORBIDDEN)

    # get start and end query string or set default values to none
    start = request.query_params.get('start', None)
    end = request.query_params.get('end', None)
    get_lesson = request.query_params.get('get_lesson', 'true').lower() in ('true', 't', 'yes', 'y', '1')
    event_id = request.query_params.get('event_id', None)
    is_instructor = False
    instructor_id = None

    if start is not None:
        start = event_datetime(start)
    if end is not None:
        end = event_datetime(end)

    sport_association = scoped_queryset(request, SportAssociation.objects).get(user=request.user)
    # get course subscriptions for the current subscription
    courses = scoped_queryset(request, Course.objects).filter(sport_association=sport_association).values_list('course_id', flat=True)

    courses_colors = get_course_colors(sport_association.sport_association_id)

    if acting_user(request) is not None and acting_user(request) is not None and acting_user(request).is_collaborator:
        # check if it's an instructor
        instructor = Instructor.objects.filter(user=request.user, associated_user_id=str(acting_user(request).user_id)).first()
        instructor_id = str(instructor.instructor_id) if instructor is not None else None
        if instructor_id is not None:
            is_instructor = True
            attentance_registries = scoped_queryset(request, AttendanceRegistry.objects).filter(events__iregex=instructor_id)
            courses = attentance_registries.filter(
                course_id__in=courses
            ).values_list('course_id', flat=True)


    for idx, course in enumerate(courses):
        courses_colors[course] = ColorPalette.colors[idx] if idx < len(ColorPalette.colors) else ColorPalette.colors[0]
    registries = scoped_queryset(request, AttendanceRegistry.objects).filter(course_id__in=courses)
    attendace_days = scoped_queryset(request, AttendanceDay.objects).filter(attendance_registry__in=registries).select_related('attendance_registry', 'attendance_registry__course')

    events = []
    for registry in registries:
        if registry.events:
            for event in registry.events:
                assigned = event.get('extendedProps', {}).get('instructor') or []
                if isinstance(assigned, dict):
                    assigned = [assigned]
                if instructor_id and not any(isinstance(item, dict) and str(item.get('instructor_id')) == instructor_id for item in assigned):
                    continue
                if event_id is not None and event_id != event['event_id']:
                    continue
                # apply filter by start and end date if present
                if start is not None and end is not None:
                    # check if the event is in the range otherwise go to the next event
                    if not start <= event_datetime(event['start']) < end:
                        continue
                    # filter attendance days by date
                    # registry_attendance_day = attendace_days.filter(
                    #     date__in=[start, end]
                    # )
                registry_attendance_day = attendace_days.filter(
                    attendance_registry=registry,
                    title=event['title'],
                    date=event['start']
                ).first()

                if 'extendedProps' not in event.keys():
                    event['extendedProps'] = {}

                if 'className' not in event.keys():
                    event["className"] = courses_colors[registry.course.course_id],

                if registry_attendance_day is not None:
                    event['extendedProps']['attendace_day_id'] = registry_attendance_day.attendance_day_id
                    if get_lesson:
                        event['extendedProps']['lesson'] = get_extended_prop_for_attendance_day(registry_attendance_day)
                event['extendedProps']['course'] = registry.course.course_id
                # set in the description the prefix of the course
                if 'description' not in event['extendedProps'].keys():
                    event['extendedProps']['description'] = f"{registry.course.title} - {event['title']}"
                event['id'] = event['event_id']
                events.append(event)

    if can_manage_events(request, 'read'):
        global_calendar_events, _ = GlobalCalendarEvents.objects.get_or_create(sport_association=sport_association)
        if global_calendar_events.events:
            for event in global_calendar_events.events:
                if event_id is not None and event.get('event_id') != event_id:
                    continue
                event_start = event_datetime(event['start'])
                if (start is not None and event_start < start) or (end is not None and event_start >= end):
                    continue
                event['id'] = event['event_id']
                events.append(event)

    data = {
        'events': events,
    }

    return Response({'data': data}, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAuthenticated, IsAssociationUser])
@transaction.atomic
def full_events_calendar_update(request):
    # Lock the association as well as existing rows so concurrent first writes
    # cannot create duplicate calendars or lose an unrelated event.
    sport_association = scoped_queryset(request, SportAssociation.objects).select_for_update().get(user=request.user)
    global_calendar_events, _ = GlobalCalendarEvents.objects.get_or_create(sport_association=sport_association)
    previous_ids = {event['event_id'] for event in global_calendar_events.events or []}
    global_calendar_events.events = mutate_events(request, global_calendar_events.events or [])

    events_ids = [event['event_id'] for event in global_calendar_events.events]
    Reminders.objects.filter(sport_association=sport_association, event_id__in=previous_ids-set(events_ids)).delete()
    reminders = Reminders.objects.filter(sport_association=sport_association, event_id__in=events_ids)
    # loop through events to update reminders
    for event in global_calendar_events.events:
        current_reminder = reminders.filter(event_id=event['event_id']).first()
        if current_reminder is None and 'extendedProps' in event.keys() and \
                'reminder_enabled' in event['extendedProps'] and \
                event['extendedProps']['reminder_enabled']:
            start_date = parse_datetime(event['start'])
            subtract_seconds = get_seconds_from_reminder_units(
                event['extendedProps']['reminder_amount'],
                event['extendedProps']['reminder_unit']
            )
            send_at = start_date - timedelta(seconds=subtract_seconds)
            reminder_text = f"{event['extendedProps']['reminder_amount']} {REMINDER_UNITS_MAP_TEXT[event['extendedProps']['reminder_unit']]}"
            instructor = None
            if 'extendedProps' in event.keys() and 'instructor' in event['extendedProps']:
                try:
                    instructor_id = event['extendedProps']['instructor']['instructor_id']
                    instructor = Instructor.objects.filter(user=request.user, instructor_id=instructor_id).first()
                except Exception as e:
                    logger.error(f"Error getting instructor: {e}")

            reminder = Reminders.objects.create(
                event_id=event['event_id'],
                event_title=event['title'],
                event_description=event['extendedProps']['description'] if 'extendedProps' in event.keys() and 'description' in event['extendedProps'] else '',
                event_course_title=event['extendedProps']['course_title'] if 'extendedProps' in event.keys() and 'course_title' in event['extendedProps'] else None,
                event_reminder_text=reminder_text,
                send_at=send_at,
                user=request.user,
                instructor=instructor,
                sport_association=sport_association
            )
            reminder.save()
        elif current_reminder is not None and 'extendedProps' in event.keys() and \
                'reminder_enabled' in event['extendedProps'] and \
                not event['extendedProps']['reminder_enabled']:
            current_reminder.delete()
        # update reminder
        elif current_reminder is not None and 'extendedProps' in event.keys() and \
                'reminder_enabled' in event['extendedProps']:
            start_date = parse_datetime(event['start'])
            subtract_seconds = get_seconds_from_reminder_units(
                event['extendedProps']['reminder_amount'],
                event['extendedProps']['reminder_unit']
            )
            send_at = start_date - timedelta(seconds=subtract_seconds)
            instructor = None
            if 'extendedProps' in event.keys() and 'instructor' in event['extendedProps']:
                try:
                    instructor_id = event['extendedProps']['instructor']['instructor_id']
                    instructor = Instructor.objects.filter(user=request.user, instructor_id=instructor_id).first()
                except Exception as e:
                    logger.error(f"Error getting instructor: {e}")

            reminder_text = f"{event['extendedProps']['reminder_amount']} {REMINDER_UNITS_MAP_TEXT[event['extendedProps']['reminder_unit']]}"
            current_reminder.event_title = event['title']
            current_reminder.event_description = event['extendedProps']['description'] if 'extendedProps' in event.keys() and 'description' in event['extendedProps'] else ''
            current_reminder.event_course_title = event['extendedProps']['course_title'] if 'extendedProps' in event.keys() and 'course_title' in event['extendedProps'] else None
            current_reminder.event_reminder_text = reminder_text
            current_reminder.send_at = send_at
            current_reminder.instructor = instructor
            current_reminder.save()


    global_calendar_events.save()
    return Response({"message": "Events added."}, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated, IsAssociationUser])
def full_events_calendar_export(request):
    """
    API endpoint to get the attendance registry for the current course
    """
    # get query param course_id
    course_id = request.GET.get('course_id', None)

    if course_id is not None:
        is_valid_uuid(course_id)

    if request.user.role == User.ATHLETE:
        return Response({'error: not allowed.'}, status.HTTP_403_FORBIDDEN)

    # get course subscriptions for the current subscription
    courses = scoped_queryset(request, Course.objects).filter(sport_association=request.user.sport_association).values_list('course_id', flat=True)
    # dict with random hex color for each course
    if course_id is not None:
        courses = courses.filter(course_id=course_id)

    registries = scoped_queryset(request, AttendanceRegistry.objects).filter(course_id__in=courses)

    cal = Calendar()
    for registry in registries:
        if registry.events:
            for event in registry.events:
                cal_event = Event()
                cal_event.add('summary', event['title'])
                start_dt = parse_datetime(event['start'])
                if event['end'] is not None and event['end'] != "None":
                    end_dt = parse_datetime(event['end'])
                else:
                    # For all day events or events without a specific end time, use the start time +1 hour or customize
                    end_dt = start_dt + timedelta(hours=1)
                cal_event.add('dtstart', start_dt)
                cal_event.add('dtend', end_dt)
                cal_event.add('dtstamp', datetime.now())
                cal_event['uid'] = event['event_id']  # Use event ID as UID for uniqueness
                if 'extendedProps' in event.keys():
                    if 'instructor' in event['extendedProps'] and \
                        isinstance(event['extendedProps']['instructor'], dict) and \
                        event['extendedProps']['instructor'] is not None and \
                        'label' in event['extendedProps']['instructor']:
                        cal_event.add('description', f"Instructor: {event['extendedProps']['instructor']['label']}")
                cal.add_component(cal_event)

    response = HttpResponse(cal.to_ical(), content_type="text/calendar")
    response['Content-Disposition'] = 'attachment; filename="events.ics"'
    return response
